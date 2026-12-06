"""Alerts: the device-offline watchdog and the alert list (ALRT-01..04).

Sync SQLAlchemy plus one async loop, no FastAPI import. One active alert (open or
acknowledged) exists per type and source: the partial unique index uq_alert_open enforces
it and `open_alert` uses INSERT ... ON CONFLICT DO NOTHING, so racing writers never raise.
Nothing here commits except `check_once`, which owns its session.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from . import records
from .models import Alert, Device, Room, Sensor

log = logging.getLogger("uvicorn.error")

OFFLINE_TIMEOUT_DEFAULT_S = 15
WATCHDOG_INTERVAL_S = 1.0

TYPE_TEXT = {
    "device_offline": "Dispositivo desconectado",
    "out_of_range": "Fuera de rango",
    "sensor_stale": "Sensor sin datos",
}
STATUS_TEXT = {"open": "Abierta", "acknowledged": "Reconocida", "resolved": "Resuelta"}
STATUS_FILTERS = {
    "activas": ("open", "acknowledged"),
    "abiertas": ("open",),
    "reconocidas": ("acknowledged",),
    "resueltas": ("resolved",),
    "todas": ("open", "acknowledged", "resolved"),
}
ACTIVE = STATUS_FILTERS["activas"]


def offline_timeout_s(session):
    """Seconds of silence before the device counts as disconnected (settings, else 15)."""
    try:
        value = int(records.get_setting(session, "offline_timeout_s"))
    except (TypeError, ValueError):
        return OFFLINE_TIMEOUT_DEFAULT_S
    return value if value > 0 else OFFLINE_TIMEOUT_DEFAULT_S


def open_alert(session, type, message, now, severity="warning", room_id=None, sensor_id=None, value=None, source="board"):
    """Open an alert unless one of the same type and origin is already active.

    Returns the new id, or None when the unique index skipped a duplicate. Does not commit."""
    stmt = (
        pg_insert(Alert)
        .values(
            ts=now,
            type=type,
            severity=severity,
            room_id=room_id,
            sensor_id=sensor_id,
            message=message,
            value=value,
            status="open",
            source=source,
        )
        .on_conflict_do_nothing()
        .returning(Alert.id)
    )
    return session.execute(stmt).scalar()


def resolve_alerts(session, type, now, room_id=None, sensor_id=None):
    """Resolve the active alerts of this type and origin; returns how many were resolved."""
    stmt = (
        update(Alert)
        .where(
            Alert.type == type,
            Alert.status.in_(ACTIVE),
            Alert.sensor_id.is_(None) if sensor_id is None else Alert.sensor_id == sensor_id,
            Alert.room_id.is_(None) if room_id is None else Alert.room_id == room_id,
        )
        .values(status="resolved", resolved_at=now)
    )
    return session.execute(stmt).rowcount


def _device_source(session):
    return "sim" if records.get_setting(session, "device_source") == "sim" else "board"


def check_device_offline(session, now):
    """Open (or heal) the device_offline alert from the device's silence. Does not commit.

    The device row is locked first, the same lock record_sync takes, so a check racing with a
    sync sees either the whole sync or none of it. Returns "opened", "resolved" or None."""
    device = session.scalar(
        select(Device).order_by(Device.id).limit(1).with_for_update().execution_options(populate_existing=True)
    )
    if device is None or device.last_seen_at is None:
        return None
    silent_s = (now - device.last_seen_at).total_seconds()
    if silent_s >= offline_timeout_s(session):
        source = _device_source(session)
        message = "Dispositivo %s desconectado: sin señal desde hace %d s" % (device.name, int(silent_s))
        if open_alert(session, "device_offline", message, now, severity="critical", source=source) is None:
            return None
        records.add_event(session, "device_offline", ts=now, payload={"device": device.name}, source=source)
        return "opened"
    # Fresh again: symmetric to the sync path, so a lost race heals on the next tick.
    return "resolved" if resolve_alerts(session, "device_offline", now) else None


def device_seen(session, device, prev_seen, now, source):
    """Called from record_sync after the device row is locked: the device spoke.

    Resolves an active device_offline alert and records 'device_online' when something was
    resolved, the device had never reported, or it had been silent for the offline timeout."""
    resolved = resolve_alerts(session, "device_offline", now)
    back = prev_seen is None or (now - prev_seen).total_seconds() >= offline_timeout_s(session)
    if resolved or back:
        records.add_event(session, "device_online", ts=now, payload={"device": device.name}, source=source)


def check_once(sessions):
    """One watchdog tick on its own session."""
    with sessions() as session:
        result = check_device_offline(session, datetime.now(timezone.utc))
        session.commit()
        return result


async def watchdog(sessions, interval_s=WATCHDOG_INTERVAL_S):
    """Run the offline check forever; a failing tick is logged and retried on the next one."""
    while True:
        try:
            await asyncio.to_thread(check_once, sessions)
        except Exception:
            log.exception("falló una comprobación del vigilante de conexión")
        await asyncio.sleep(interval_s)


def watchdog_enabled(environ):
    """On unless ALERT_WATCHDOG is exactly '0' (only the test fixtures set that)."""
    return environ.get("ALERT_WATCHDOG") != "0"


def list_alerts(session, estado="activas", page=1, per_page=50):
    """Alerts with the given status filter, newest first (ts, then id descending)."""
    statuses = STATUS_FILTERS.get(estado)
    if statuses is None:
        raise ValueError("Estado no válido")
    page = max(1, int(page))
    stmt = (
        select(Alert)
        .where(Alert.status.in_(statuses))
        .order_by(Alert.ts.desc(), Alert.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
    )
    return list(session.scalars(stmt))


def alert_rows(session, alerts):
    """The alerts as dicts the page shows: Spanish type and status, origin name, local time."""
    rooms = {r.id: r.name for r in session.scalars(select(Room))}
    sensors = {s.id: s.name for s in session.scalars(select(Sensor))}
    rows = []
    for a in alerts:
        if a.sensor_id is not None:
            origin = sensors.get(a.sensor_id, "Sensor")
        elif a.room_id is not None:
            origin = rooms.get(a.room_id, "Habitación")
        else:
            origin = "Dispositivo"
        rows.append(
            {
                "id": a.id,
                "time_text": a.ts.astimezone().strftime("%d/%m %H:%M:%S"),
                "type_text": TYPE_TEXT.get(a.type, a.type),
                "severity": a.severity,
                "origin": origin,
                "message": a.message,
                "status": a.status,
                "status_text": STATUS_TEXT[a.status],
                "simulated": a.source in records.SIM_SOURCES,
                "acknowledged_text": None
                if a.acknowledged_at is None
                else a.acknowledged_at.astimezone().strftime("%d/%m %H:%M:%S"),
                "resolved_text": None
                if a.resolved_at is None
                else a.resolved_at.astimezone().strftime("%d/%m %H:%M:%S"),
            }
        )
    return rows
