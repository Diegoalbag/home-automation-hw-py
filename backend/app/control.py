"""Service layer for the house: device auth, config document, sync state, mode and manual switch.

Sync SQLAlchemy only, no FastAPI import, so the web routes, the device endpoint, the
simulator tests and later plans all call the same functions. Functions that change
configuration bump settings.config_version in the same transaction (CTRL-01).
"""
import hashlib
import json
import math
import re
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from . import alerts, records
from .models import Device, Room, Rule, Sensor, Setting

# The badge turns "sin señal" when the last device report is at least this old (seconds), or two
# sync intervals when the interval is longer than 2.5 s so a slow interval does not flash it.
BADGE_OFFLINE_S = 5.0

# Global parameters: the firmware clamps sync_ms to the same range (contract section 8).
SYNC_MS_MIN = 500
SYNC_MS_MAX = 60000
OFFLINE_S_MIN = 5
OFFLINE_S_MAX = 600
SYNC_MS_DEFAULT = 1000


# The comparisons a rule may use (same five as the engine and the rules table).
OPS = ("<", "<=", ">", ">=", "==")


class RoomNotFound(LookupError):
    pass


class RuleNotFound(LookupError):
    pass


class SensorNotFound(LookupError):
    pass


# Longest sensor name and unit, counted in Unicode code points after trimming and NFC.
NAME_MAX = 40
UNIT_MAX = 12


def token_matches(given, token_hash):
    """Fail closed: an empty token or hash never validates; compare sha256 in constant time."""
    if not given or not token_hash:
        return False
    digest = hashlib.sha256(given.encode("utf-8")).hexdigest()
    return secrets.compare_digest(digest, token_hash)


def authenticate_device(session, name, token):
    """The Device called `name` when the token matches its hash, else None (same for both failures)."""
    device = session.scalar(select(Device).where(Device.name == name))
    if device is None:
        return None
    if not token_matches(token, device.token_hash):
        return None
    return device


def get_config_version(session):
    return int(session.scalar(select(Setting.value).where(Setting.key == "config_version")))


def bump_config_version(session):
    """Add exactly 1 in SQL (integer cast, never a float). Does not commit: the caller's
    change and the bump share one transaction; PostgreSQL's row lock serializes bumps."""
    value = session.execute(
        text(
            "UPDATE settings SET value = (CAST(value AS integer) + 1)::text "
            "WHERE key = 'config_version' RETURNING value"
        )
    ).scalar_one()
    return int(value)


def _num(x):
    """A whole float becomes an int so the payload stays small and equals the seed document."""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def build_device_config(session):
    """The full document the device applies (same key set as shared/sala_config.json)."""
    sync_ms = int(session.scalar(select(Setting.value).where(Setting.key == "sync_ms")))
    sensors = []
    for s in session.scalars(select(Sensor).order_by(Sensor.id)):
        sensors.append(
            {
                "id": s.id,
                "room_id": s.room_id,
                "name": s.name,
                "unit": s.unit,
                "driver": s.driver,
                "pin": s.pin,
                "poll_ms": s.poll_ms,
                "deadband": _num(s.deadband),
                "params": json.loads(s.params_json),
            }
        )
    rooms = []
    for r in session.scalars(select(Room).order_by(Room.id)):
        room = {
            "id": r.id,
            "name": r.name,
            "light": {"pin": r.light_pin, "active_high": r.light_active_high},
            "mode": r.mode,
            "manual_on": r.manual_on,
            "default_on": r.default_on,
        }
        rules = session.scalars(
            select(Rule).where(Rule.room_id == r.id, Rule.enabled.is_(True)).order_by(Rule.role, Rule.position)
        ).all()
        if rules:
            auto = {"require": [], "trigger": []}
            for rule in rules:
                auto[rule.role].append(
                    {
                        "sensor_id": rule.sensor_id,
                        "op": rule.op,
                        "threshold": _num(rule.threshold),
                        "hyst": _num(rule.hysteresis),
                    }
                )
            auto["hold_s"] = _num(r.hold_s)
            auto["min_on_s"] = _num(r.min_on_s)
            auto["min_off_s"] = _num(r.min_off_s)
            room["auto"] = auto
        rooms.append(room)
    return {"version": get_config_version(session), "sync_ms": sync_ms, "sensors": sensors, "rooms": rooms}


def record_sync(session, device, body, now):
    """Store what the device reported: device, sensor and room state, plus the events and alerts
    that follow from it (connection changes, offline alert resolved).

    Does not commit. The device row is locked first, so a watchdog check running at the same
    moment sees all of this sync or none of it. Unknown sensor or room ids are skipped, a null
    value keeps last_value.
    """
    session.execute(
        select(Device).where(Device.id == device.id).with_for_update().execution_options(populate_existing=True)
    )
    prev_seen = device.last_seen_at
    source = "sim" if body.sim else "board"
    device.last_seen_at = now
    device.online = True
    device.applied_version = body.config_version

    sensors = {s.id: s for s in session.scalars(select(Sensor).where(Sensor.device_id == device.id))}
    for reading in body.readings:
        sensor = sensors.get(reading.sensor_id)
        if sensor is None or reading.value is None:
            continue
        sensor.last_value = reading.value
        sensor.last_at = now - timedelta(milliseconds=reading.age_ms)
        if sensor.enabled:
            records.store_reading(session, sensor, reading.value, sensor.last_at, source)
            alerts.check_range(session, sensor, reading.value, now, source)

    rooms = {r.id: r for r in session.scalars(select(Room).where(Room.device_id == device.id))}
    for light in body.lights:
        room = rooms.get(light.room_id)
        if room is None:
            continue
        if room.light_on is None or room.light_on != light.on:
            records.add_event(
                session,
                "light",
                ts=now,
                room_id=room.id,
                payload={"on": light.on, "reason": light.reason},
                source=source,
            )
        room.light_on = light.on
        room.light_reason = light.reason
        room.light_at = now

    for event in body.events:
        records.add_event(session, "dev_" + event.type, ts=now - timedelta(milliseconds=event.age_ms), source=source)

    stmt = pg_insert(Setting).values(key="device_source", value=source)
    session.execute(stmt.on_conflict_do_update(index_elements=[Setting.key], set_={"value": stmt.excluded.value}))
    alerts.device_seen(session, device, prev_seen, now, source)
    alerts.check_stale(session, device, now, source)


def _room_for_update(session, room_id):
    room = session.scalar(select(Room).where(Room.id == room_id).with_for_update())
    if room is None:
        raise RoomNotFound(room_id)
    return room


def set_room_mode(session, room_id, mode, user_id=None):
    """Change a room's mode. Returns the new config version, or None when nothing changed.
    The change and its event commit together."""
    if mode not in ("auto", "manual"):
        raise ValueError("Modo no válido: debe ser Auto o Manual")
    room = _room_for_update(session, room_id)
    if room.mode == mode:
        session.rollback()
        return None
    room.mode = mode
    records.add_event(session, "mode", room_id=room_id, user_id=user_id, payload={"mode": mode}, source="app")
    version = bump_config_version(session)
    session.commit()
    return version


def set_manual_on(session, room_id, on, user_id=None):
    """Turn a Manual room's light on or off. Returns the new version, or None when unchanged."""
    room = _room_for_update(session, room_id)
    if room.mode != "manual":
        session.rollback()
        raise ValueError("Cambia la habitación a Manual primero")
    on = bool(on)
    if room.manual_on == on:
        session.rollback()
        return None
    room.manual_on = on
    records.add_event(
        session, "config", room_id=room_id, user_id=user_id, payload={"what": "manual", "on": on}, source="app"
    )
    version = bump_config_version(session)
    session.commit()
    return version


def parse_number(text, label):
    """A finite float from form text; a decimal comma is accepted. `label` is 'umbral' or a full
    subject such as 'La histéresis'. Empty, non-numeric, NaN and infinite input are refused."""
    subject = label if label[:1].isupper() else "El " + label
    message = "%s debe ser un número" % subject
    try:
        value = float((text or "").strip().replace(",", "."))
    except ValueError:
        raise ValueError(message) from None
    if not math.isfinite(value):
        raise ValueError(message)
    return value


def _sensor_of_room(session, sensor_id, room_id):
    message = "El sensor no pertenece a esta habitación"
    try:
        sensor_id = int(str(sensor_id).strip())
    except ValueError:
        raise ValueError(message) from None
    sensor = session.get(Sensor, sensor_id)
    if sensor is None or sensor.room_id != room_id:
        raise ValueError(message)
    return sensor


def update_rule(session, room_id, rule_id, sensor_id, op, threshold, hysteresis, user_id=None):
    """Edit one condition of a room. Threshold and hysteresis arrive as form text.

    Returns the new config version, or None when nothing changed. Nothing is written (and
    the version stays) when any field is refused."""
    _room_for_update(session, room_id)
    try:
        rule = session.get(Rule, rule_id)
        if rule is None or rule.room_id != room_id:
            raise RuleNotFound(rule_id)
        if op not in OPS:
            raise ValueError("Comparación no válida")
        sensor = _sensor_of_room(session, sensor_id, room_id)
        threshold = parse_number(threshold, "umbral")
        hysteresis = parse_number(hysteresis, "La histéresis")
        if hysteresis < 0:
            raise ValueError("La histéresis no puede ser negativa")
        if op == "==" or hysteresis == 0:
            hysteresis = 0.0  # equality ignores hysteresis; also normalizes -0
        if (rule.sensor_id, rule.op, rule.threshold, rule.hysteresis) == (sensor.id, op, threshold, hysteresis):
            session.rollback()
            return None
        rule.sensor_id, rule.op, rule.threshold, rule.hysteresis = sensor.id, op, threshold, hysteresis
        records.add_event(
            session,
            "config",
            room_id=room_id,
            sensor_id=sensor.id,
            user_id=user_id,
            payload={
                "what": "rule",
                "rule_id": rule_id,
                "sensor_id": sensor.id,
                "op": op,
                "threshold": threshold,
                "hysteresis": hysteresis,
            },
            source="app",
        )
        version = bump_config_version(session)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return version


def _clean_text(text, subject, max_len, required):
    """Trim, NFC-normalize and check one text field; returns the text, or None when an optional
    field is empty. `subject` is the Spanish noun phrase of the message ('El nombre', 'La unidad').
    Length counts code points; any control character (category Cc, such as a newline) is refused."""
    value = unicodedata.normalize("NFC", (text or "").strip())
    if not value:
        if required:
            raise ValueError("%s no puede estar vacío" % subject)
        return None
    if any(unicodedata.category(ch) == "Cc" for ch in value):
        raise ValueError("%s contiene caracteres no válidos" % subject)
    if len(value) > max_len:
        raise ValueError("%s no puede tener más de %d caracteres" % (subject, max_len))
    return value


_ROOM_ID_RE = re.compile(r"[0-9]{1,9}")


def _room_choice(session, text):
    """'' is no room; otherwise the id of an existing room, else 'Habitación no válida'."""
    text = (text or "").strip()
    if not text:
        return None
    if _ROOM_ID_RE.fullmatch(text) is None or session.get(Room, int(text)) is None:
        raise ValueError("Habitación no válida")
    return int(text)


def _optional_bound(text, subject):
    """An empty bound means no limit on that side; otherwise a finite number (comma or point)."""
    if not (text or "").strip():
        return None
    return parse_number(text, subject)


def update_sensor(session, sensor_id, name, room_id, unit, enabled, valid_min, valid_max, user_id=None, now=None):
    """Edit what the user may change about a sensor: name, room, unit, enabled and the valid range.

    Everything but `enabled` arrives as form text. Hardware columns (pin, driver, params_json,
    poll_ms, deadband) are never written. Returns (changed, version): changed is False when the
    stored values already match; version is the new config version when the device document
    changed (name, room or unit), else None. Nothing is written when any field is refused."""
    sensor = session.scalar(
        select(Sensor).where(Sensor.id == sensor_id).with_for_update().execution_options(populate_existing=True)
    )
    if sensor is None:
        session.rollback()
        raise SensorNotFound(sensor_id)
    try:
        # the first failing check wins, in this fixed order
        new_name = _clean_text(name, "El nombre", NAME_MAX, True)
        new_room = _room_choice(session, room_id)
        new_unit = _clean_text(unit, "La unidad", UNIT_MAX, False)
        new_min = _optional_bound(valid_min, "El mínimo válido")
        new_max = _optional_bound(valid_max, "El máximo válido")
        if new_min is not None and new_max is not None and new_min > new_max:
            raise ValueError("El mínimo válido no puede ser mayor que el máximo")
        for rule in session.scalars(select(Rule).where(Rule.sensor_id == sensor.id)):
            if rule.room_id != new_room:
                room = session.get(Room, rule.room_id)
                raise ValueError(
                    "El sensor se usa en una regla de %s: cambia la regla antes de moverlo" % room.name
                )
        new_enabled = bool(enabled)
        wanted = {
            "name": new_name,
            "room_id": new_room,
            "unit": new_unit,
            "enabled": new_enabled,
            "valid_min": new_min,
            "valid_max": new_max,
        }
        changed = [k for k, v in wanted.items() if getattr(sensor, k) != v]
        if not changed:
            session.rollback()
            return False, None
        old_room = sensor.room_id
        for key in changed:
            setattr(sensor, key, wanted[key])
        now = now or datetime.now(timezone.utc)
        records.add_event(
            session,
            "config",
            room_id=sensor.room_id,
            sensor_id=sensor.id,
            user_id=user_id,
            payload={"what": "sensor", "sensor_id": sensor.id, "fields": changed},
            source="app",
        )
        version = bump_config_version(session) if {"name", "room_id", "unit"} & set(changed) else None
        if "room_id" in changed or not new_enabled:
            # alerts carry the room they were opened under: close them under the old room too
            for room in {old_room, sensor.room_id}:
                alerts.resolve_alerts(session, "sensor_stale", now, room_id=room, sensor_id=sensor.id)
                alerts.resolve_alerts(session, "out_of_range", now, room_id=room, sensor_id=sensor.id)
        if new_enabled:
            source = "sim" if records.get_setting(session, "device_source") == "sim" else "board"
            alerts.check_range(session, sensor, sensor.last_value, now, source)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return True, version


def get_settings(session):
    """The two editable global parameters; a missing offline_timeout_s row reads as the default."""
    try:
        sync_ms = int(records.get_setting(session, "sync_ms"))
    except (TypeError, ValueError):
        sync_ms = SYNC_MS_DEFAULT
    return {"sync_ms": sync_ms, "offline_timeout_s": alerts.offline_timeout_s(session)}


_WHOLE_RE = re.compile(r"[0-9]+")


def _whole_number(text, message, low, high, range_message):
    """Only ASCII digits (no sign, decimal point, exponent or non-ASCII digit), within [low, high]."""
    text = (text or "").strip()
    if _WHOLE_RE.fullmatch(text) is None:
        raise ValueError(message)
    value = int(text) if len(text) <= 9 else high + 1  # a long digit string is simply too big
    if not low <= value <= high:
        raise ValueError(range_message)
    return value


def update_settings(session, sync_ms, offline_timeout_s, user_id=None):
    """Edit the sync interval (device document) and the offline timeout (server side only).

    Both arrive as form text. Checks run in this order: sync_ms (whole number, range),
    offline_timeout_s (whole number, range), then offline x 1000 >= 2 x sync_ms. Returns
    (changed, version): version is the new config version when sync_ms changed, else None."""
    try:
        session.execute(
            select(Setting).where(Setting.key.in_(("sync_ms", "offline_timeout_s"))).with_for_update()
        ).all()
        new_sync = _whole_number(
            sync_ms,
            "El intervalo de sincronización debe ser un número entero de milisegundos",
            SYNC_MS_MIN,
            SYNC_MS_MAX,
            "El intervalo de sincronización debe estar entre %d y %d ms" % (SYNC_MS_MIN, SYNC_MS_MAX),
        )
        new_offline = _whole_number(
            offline_timeout_s,
            "El tiempo de desconexión debe ser un número entero de segundos",
            OFFLINE_S_MIN,
            OFFLINE_S_MAX,
            "El tiempo de desconexión debe estar entre %d y %d s" % (OFFLINE_S_MIN, OFFLINE_S_MAX),
        )
        if new_offline * 1000 < 2 * new_sync:
            raise ValueError("El tiempo de desconexión debe ser al menos el doble del intervalo de sincronización")
        current = get_settings(session)
        changed = [
            key
            for key, value in (("sync_ms", new_sync), ("offline_timeout_s", new_offline))
            if current[key] != value
        ]
        if not changed:
            session.rollback()
            return False, None
        for key in changed:
            stmt = pg_insert(Setting).values(key=key, value=str(new_sync if key == "sync_ms" else new_offline))
            session.execute(stmt.on_conflict_do_update(index_elements=[Setting.key], set_={"value": stmt.excluded.value}))
        records.add_event(
            session, "config", user_id=user_id, payload={"what": "settings", "keys": changed}, source="app"
        )
        version = bump_config_version(session) if "sync_ms" in changed else None
        session.commit()
    except Exception:
        session.rollback()
        raise
    return True, version


def _age_s(now, then):
    if then is None:
        return None
    return max(0, int((now - then).total_seconds()))


def snapshot(session, now=None):
    """Everything the dashboard shows. `online` comes only from last_seen_at, never the column."""
    now = now or datetime.now(timezone.utc)
    device = session.scalar(select(Device).order_by(Device.id).limit(1))
    source = session.scalar(select(Setting.value).where(Setting.key == "device_source"))
    threshold_s = max(BADGE_OFFLINE_S, 2 * get_settings(session)["sync_ms"] / 1000)
    online = (
        device is not None
        and device.last_seen_at is not None
        and (now - device.last_seen_at).total_seconds() < threshold_s
    )
    dev = {
        "name": device.name if device else None,
        "online": bool(online),
        "age_s": _age_s(now, device.last_seen_at) if device else None,
        "source": source,
        "applied_version": device.applied_version if device else None,
        "config_version": get_config_version(session),
    }
    rooms = []
    for r in session.scalars(select(Room).order_by(Room.id)):
        rules = session.scalars(select(Rule).where(Rule.room_id == r.id).order_by(Rule.role, Rule.position, Rule.id))
        rooms.append(
            {
                "id": r.id,
                "name": r.name,
                "mode": r.mode,
                "manual_on": r.manual_on,
                "default_on": r.default_on,
                "light_on": r.light_on,
                "light_reason": r.light_reason,
                "light_age_s": _age_s(now, r.light_at),
                "hold_s": _num(r.hold_s),
                "min_on_s": _num(r.min_on_s),
                "min_off_s": _num(r.min_off_s),
                "rules": [
                    {
                        "id": x.id,
                        "role": x.role,
                        "position": x.position,
                        "sensor_id": x.sensor_id,
                        "op": x.op,
                        "threshold": _num(x.threshold),
                        "hysteresis": _num(x.hysteresis),
                    }
                    for x in rules
                ],
            }
        )
    sensors = [
        {
            "id": s.id,
            "room_id": s.room_id,
            "name": s.name,
            "unit": s.unit,
            "driver": s.driver,
            "enabled": s.enabled,
            "value": s.last_value,
            "age_s": _age_s(now, s.last_at),
        }
        for s in session.scalars(select(Sensor).order_by(Sensor.id))
    ]
    return {"server_time": now.isoformat(), "device": dev, "rooms": rooms, "sensors": sensors}
