"""What the house did, stored: settings lookup and the events table (DATA-02).

Sync SQLAlchemy only, no FastAPI import. Functions here never commit: the caller's change
and its event share one transaction, so a refused change leaves no event behind.
"""
import json
from datetime import datetime, timezone

from sqlalchemy import select

from .models import Event, Reading, Room, Sensor, Setting, User

# A sensor with a steady value still gets a stored row at least this often (seconds).
HEARTBEAT_S = 10.0

# Rows whose source is one of these are shown as simulated everywhere.
SIM_SOURCES = ("sim", "demo")

SOURCE_TEXT = {"board": "placa", "sim": "simulador", "demo": "simulado (demo)", "app": "app"}


def get_setting(session, key, default=None):
    """The text value of a settings row, or `default` when the key is missing."""
    value = session.scalar(select(Setting.value).where(Setting.key == key))
    return default if value is None else value


def add_event(session, type, ts=None, room_id=None, sensor_id=None, user_id=None, payload=None, source="app"):
    """Insert one event (ts defaults to the UTC time now). Does not commit."""
    event = Event(
        ts=ts or datetime.now(timezone.utc),
        type=type,
        room_id=room_id,
        sensor_id=sensor_id,
        user_id=user_id,
        payload_json=None if payload is None else json.dumps(payload, sort_keys=True, ensure_ascii=False),
        source=source,
    )
    session.add(event)
    return event


def should_store(prev_value, prev_ts, value, ts, deadband):
    """The downsampling rule: first row, a change larger than the deadband, or the heartbeat."""
    if prev_value is None:
        return True
    if abs(value - prev_value) > deadband:
        return True
    return (ts - prev_ts).total_seconds() >= HEARTBEAT_S


def store_reading(session, sensor, value, ts, source):
    """Insert a readings row when `should_store` says so. Returns whether it inserted. No commit."""
    last = session.execute(
        select(Reading.value, Reading.ts)
        .where(Reading.sensor_id == sensor.id)
        .order_by(Reading.ts.desc(), Reading.id.desc())
        .limit(1)
    ).first()
    prev_value, prev_ts = (None, None) if last is None else (last.value, last.ts)
    if not should_store(prev_value, prev_ts, value, ts, sensor.deadband):
        return False
    session.add(Reading(sensor_id=sensor.id, value=value, ts=ts, source=source))
    return True


def source_label(source):
    return SOURCE_TEXT.get(source, source)


_LIGHT_WHY = {"manual": "modo Manual", "default": "estado por defecto"}


def _payload(event):
    if not event.payload_json:
        return {}
    try:
        data = json.loads(event.payload_json)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def event_text(event, rooms, sensors, users):
    """The Spanish line for one event. `rooms`, `sensors`, `users` map ids to names."""
    kind, data = event.type, _payload(event)
    room = rooms.get(event.room_id, "Habitación")
    user = users.get(event.user_id, "alguien")
    if kind == "light":
        why = data.get("reason") or ""
        why = _LIGHT_WHY.get(why) or ("regla automática" if why.startswith("auto") else None)
        text = "%s: luz %s" % (room, "encendida" if data.get("on") else "apagada")
        if why:
            text += " (%s)" % why
    elif kind == "mode":
        text = "%s: modo %s (%s)" % (room, "Auto" if data.get("mode") == "auto" else "Manual", user)
    elif kind == "config":
        what = data.get("what")
        if what == "manual":
            text = "%s: %s manual pedido (%s)" % (room, "encendido" if data.get("on") else "apagado", user)
        elif what == "rule":
            text = "%s: regla editada (%s)" % (room, user)
        elif what == "sensor":
            text = "Sensor %s editado (%s)" % (sensors.get(event.sensor_id, "?"), user)
        elif what == "settings":
            text = "Ajustes globales cambiados (%s)" % user
        else:
            text = "Configuración cambiada (%s)" % user
    elif kind == "device_online":
        text = "Dispositivo %s en línea" % data.get("device", "")
    elif kind == "device_offline":
        text = "Dispositivo %s desconectado" % data.get("device", "")
    elif kind == "login":
        text = "%s inició sesión" % user
    elif kind == "logout":
        text = "%s cerró sesión" % user
    elif kind == "dev_boot":
        text = "El dispositivo arrancó"
    elif kind.startswith("dev_"):
        text = "Evento del dispositivo: %s" % kind[4:]
    else:
        text = "Evento: %s" % kind
    if event.source in SIM_SOURCES:
        text += " · simulado"
    return text


def recent_events(session, limit=20, now=None):
    """The newest events as dicts {id, ts, time_text, text, source}, ordered by ts then id descending."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone().date()
    rooms = {r.id: r.name for r in session.scalars(select(Room))}
    sensors = {s.id: s.name for s in session.scalars(select(Sensor))}
    users = {u.id: u.username for u in session.scalars(select(User))}
    rows = session.scalars(select(Event).order_by(Event.ts.desc(), Event.id.desc()).limit(limit))
    result = []
    for e in rows:
        local = e.ts.astimezone()
        fmt = "%H:%M:%S" if local.date() == today else "%d/%m %H:%M:%S"
        result.append(
            {
                "id": e.id,
                "ts": e.ts,
                "time_text": local.strftime(fmt),
                "text": event_text(e, rooms, sensors, users),
                "source": e.source,
            }
        )
    return result
