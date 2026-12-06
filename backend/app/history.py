"""History, chart series and the printable report (RPT-01..03).

Sync SQLAlchemy only, read-only, no FastAPI import. Every range is a half-open interval of
local days: [desde 00:00, hasta + 1 day 00:00), so a row at exactly the end is left out and one
at exactly the start is kept. Nothing here writes or commits.
"""
import json
import math
import re
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import case, exists, func, select

from . import alerts, records
from .models import Alert, Event, Reading, Room, Sensor, User
from .reasons import fmt_num

PER_PAGE = 50
MAX_RANGE_DAYS = 31
MAX_POINTS = 1500

MSG_DATE = "Fecha no válida: usa el formato AAAA-MM-DD"
MSG_ORDER = "La fecha inicial no puede ser posterior a la final"
MSG_SPAN = "El rango no puede superar 31 días"
MSG_SENSOR = "Sensor no válido"
MSG_ROOM = "Habitación no válida"

_ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ASCII_INT = re.compile(r"[0-9]{1,9}")


def local_tz():
    """The laptop's own time zone."""
    return datetime.now().astimezone().tzinfo


def _local_midnight(day):
    """Local midnight of `day`, timezone-aware (the system zone decides DST)."""
    return datetime.combine(day, time.min).astimezone()


def _parse_day(text):
    text = (text or "").strip()
    if _ISO_DAY.fullmatch(text) is None:
        raise ValueError(MSG_DATE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(MSG_DATE) from None


def parse_range(desde, hasta, today=None):
    """(start, end, desde_text, hasta_text) for the two date fields; ValueError carries Spanish text.

    An empty desde means yesterday and an empty hasta means today. `end` is the local midnight
    after hasta (half-open)."""
    today = today or datetime.now().astimezone().date()
    first = _parse_day(desde) if (desde or "").strip() else today - timedelta(days=1)
    last = _parse_day(hasta) if (hasta or "").strip() else today
    if first > last:
        raise ValueError(MSG_ORDER)
    if (last - first).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(MSG_SPAN)
    return (
        _local_midnight(first),
        _local_midnight(last + timedelta(days=1)),
        first.isoformat(),
        last.isoformat(),
    )


def parse_id(text, message):
    """'' gives None, an ASCII whole number gives int, anything else raises ValueError(message)."""
    text = (text or "").strip()
    if text == "":
        return None
    if _ASCII_INT.fullmatch(text) is None:
        raise ValueError(message)
    return int(text)


def parse_page(text):
    """A positive whole number, anything else page 1."""
    text = (text or "").strip()
    if _ASCII_INT.fullmatch(text) is None:
        return 1
    return max(1, int(text))


def _check_ids(session, room_id, sensor_id):
    if room_id is not None and session.get(Room, room_id) is None:
        raise ValueError(MSG_ROOM)
    if sensor_id is not None and session.get(Sensor, sensor_id) is None:
        raise ValueError(MSG_SENSOR)


def _page(total, page, per_page):
    pages = max(1, math.ceil(total / per_page))
    return min(max(1, page), pages), pages


def _local_text(ts):
    return ts.astimezone().strftime("%d/%m/%Y %H:%M:%S")


def readings_page(session, start, end, room_id=None, sensor_id=None, page=1, per_page=PER_PAGE):
    """One page of stored readings, newest first (ts, then id descending). Returns {rows, page, pages, total}."""
    _check_ids(session, room_id, sensor_id)
    where = [Reading.ts >= start, Reading.ts < end]
    if sensor_id is not None:
        where.append(Reading.sensor_id == sensor_id)
    if room_id is not None:
        where.append(Sensor.room_id == room_id)
    total = session.scalar(select(func.count()).select_from(Reading).join(Sensor, Sensor.id == Reading.sensor_id).where(*where))
    page, pages = _page(total, page, per_page)
    stmt = (
        select(Reading, Sensor, Room.name)
        .join(Sensor, Sensor.id == Reading.sensor_id)
        .outerjoin(Room, Room.id == Sensor.room_id)
        .where(*where)
        .order_by(Reading.ts.desc(), Reading.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
    )
    rows = []
    for reading, sensor, room_name in session.execute(stmt):
        text = fmt_num(reading.value)
        if sensor.unit and sensor.unit != "raw":
            text += " " + sensor.unit
        rows.append(
            {
                "id": reading.id,
                "time_text": _local_text(reading.ts),
                "sensor": sensor.name,
                "room": room_name or "—",
                "value_text": text,
                "source": reading.source,
                "source_text": records.source_label(reading.source),
                "sim": reading.source in records.SIM_SOURCES,
            }
        )
    return {"rows": rows, "page": page, "pages": pages, "total": total}


def events_page(session, start, end, room_id=None, sensor_id=None, page=1, per_page=PER_PAGE):
    """One page of stored events, newest first. Same shape as readings_page, with the Spanish text of each event."""
    _check_ids(session, room_id, sensor_id)
    where = [Event.ts >= start, Event.ts < end]
    if sensor_id is not None:
        where.append(Event.sensor_id == sensor_id)
    if room_id is not None:
        where.append(Event.room_id == room_id)
    total = session.scalar(select(func.count()).select_from(Event).where(*where))
    page, pages = _page(total, page, per_page)
    rooms = {r.id: r.name for r in session.scalars(select(Room))}
    sensors = {s.id: s.name for s in session.scalars(select(Sensor))}
    users = {u.id: u.username for u in session.scalars(select(User))}
    stmt = (
        select(Event)
        .where(*where)
        .order_by(Event.ts.desc(), Event.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
    )
    rows = []
    for e in session.scalars(stmt):
        rows.append(
            {
                "id": e.id,
                "time_text": _local_text(e.ts),
                "text": records.event_text(e, rooms, sensors, users),
                "source": e.source,
                "source_text": records.source_label(e.source),
                "sim": e.source in records.SIM_SOURCES,
            }
        )
    return {"rows": rows, "page": page, "pages": pages, "total": total}


def series(session, sensor_id, start, end, max_points=MAX_POINTS):
    """The points of one sensor in [start, end) as {points: [[epoch_ms, value], ...], sim, count}.

    Ordered by (ts, id) ascending. When more than `max_points` rows exist, every k-th one is kept
    (k = ceil(count / max_points)) and the last one is always added, so the line ends at the newest reading."""
    where = [Reading.sensor_id == sensor_id, Reading.ts >= start, Reading.ts < end]
    count, sim = session.execute(
        select(
            func.count(),
            func.coalesce(func.bool_or(Reading.source.in_(records.SIM_SOURCES)), False),
        ).where(*where)
    ).one()
    if count == 0:
        return {"points": [], "sim": False, "count": 0}
    if count <= max_points:
        rows = session.execute(select(Reading.ts, Reading.value).where(*where).order_by(Reading.ts, Reading.id)).all()
    else:
        k = math.ceil(count / max_points)
        numbered = (
            select(
                Reading.ts.label("ts"),
                Reading.value.label("value"),
                func.row_number().over(order_by=(Reading.ts, Reading.id)).label("n"),
            )
            .where(*where)
            .subquery()
        )
        rows = session.execute(
            select(numbered.c.ts, numbered.c.value)
            .where(((numbered.c.n - 1) % k == 0) | (numbered.c.n == count))
            .order_by(numbered.c.n)
        ).all()
    points = [[int(round(ts.timestamp() * 1000)), value] for ts, value in rows]
    return {"points": points, "sim": bool(sim), "count": count}


def fmt_duration(seconds):
    """'H h MM min', minutes floored: 9000 gives '2 h 30 min', 3599 gives '0 h 59 min'."""
    minutes = int(max(0, seconds) // 60)
    return "%d h %02d min" % (minutes // 60, minutes % 60)


def light_on_seconds(events, initial_on, start, end, now):
    """Seconds a light was on inside [start, min(end, now)].

    `events` is a list of (ts, on) in (ts, id) order; `initial_on` is the state before `start`.
    An interval that began before `start` is clipped to it; one still on at the end is clipped to
    min(end, now); a repeated same state is not counted twice."""
    horizon = min(end, now)
    if horizon <= start:
        return 0.0
    total = 0.0
    on = bool(initial_on)
    since = start
    for ts, state in events:
        ts = min(max(ts, start), horizon)
        state = bool(state)
        if state == on:
            continue
        if on:
            total += (ts - since).total_seconds()
        on, since = state, ts
    if on:
        total += (horizon - since).total_seconds()
    return total


def _light_state(event):
    if not event.payload_json:
        return False
    try:
        data = json.loads(event.payload_json)
    except ValueError:
        return False
    return bool(data.get("on")) if isinstance(data, dict) else False


def report(session, start, end, now=None):
    """Read-only summary of [start, end): per sensor, per room light time and alert counts.

    min, avg and max are SQL double-precision aggregates over the stored samples (the average is of
    samples, not time-weighted). Sensors and rooms come by id and alert types in alerts.TYPE_TEXT order."""
    now = now or datetime.now(timezone.utc)
    sim_expr = case((Reading.source.in_(records.SIM_SOURCES), 1), else_=0)
    stats = {
        row.sensor_id: row
        for row in session.execute(
            select(
                Reading.sensor_id,
                func.count().label("n"),
                func.min(Reading.value).label("lo"),
                func.avg(Reading.value).label("mean"),
                func.max(Reading.value).label("hi"),
                func.sum(sim_expr).label("sim"),
            )
            .where(Reading.ts >= start, Reading.ts < end)
            .group_by(Reading.sensor_id)
        )
    }
    sensors = []
    for s in session.scalars(select(Sensor).order_by(Sensor.id)):
        row = stats.get(s.id)
        n = row.n if row else 0
        sensors.append(
            {
                "id": s.id,
                "name": s.name,
                "unit": "" if not s.unit or s.unit == "raw" else s.unit,
                "n": n,
                "min": fmt_num(row.lo if row else None),
                "avg": fmt_num(row.mean if row else None),
                "max": fmt_num(row.hi if row else None),
                "sim_n": int(row.sim) if row else 0,
            }
        )

    rooms = []
    for r in session.scalars(select(Room).order_by(Room.id)):
        before = session.scalars(
            select(Event)
            .where(Event.type == "light", Event.room_id == r.id, Event.ts < start)
            .order_by(Event.ts.desc(), Event.id.desc())
            .limit(1)
        ).first()
        inside = session.scalars(
            select(Event)
            .where(Event.type == "light", Event.room_id == r.id, Event.ts >= start, Event.ts < end)
            .order_by(Event.ts, Event.id)
        ).all()
        seconds = light_on_seconds(
            [(e.ts, _light_state(e)) for e in inside],
            False if before is None else _light_state(before),
            start,
            end,
            now,
        )
        rooms.append({"id": r.id, "name": r.name, "seconds": seconds, "text": fmt_duration(seconds)})

    counts = {}
    for typ, status, n in session.execute(
        select(Alert.type, Alert.status, func.count())
        .where(Alert.ts >= start, Alert.ts < end)
        .group_by(Alert.type, Alert.status)
    ):
        counts[(typ, status)] = n
    alert_rows = []
    for typ, label in alerts.TYPE_TEXT.items():
        item = {"type": typ, "text": label}
        for status in ("open", "acknowledged", "resolved"):
            item[status] = counts.get((typ, status), 0)
        item["total"] = item["open"] + item["acknowledged"] + item["resolved"]
        alert_rows.append(item)

    has_sim = any(s["sim_n"] for s in sensors) or bool(
        session.scalar(
            select(
                exists().where(Event.ts >= start, Event.ts < end, Event.source.in_(records.SIM_SOURCES))
                | exists().where(Alert.ts >= start, Alert.ts < end, Alert.source.in_(records.SIM_SOURCES))
            )
        )
    )
    return {
        "sensors": sensors,
        "rooms": rooms,
        "alerts": alert_rows,
        "has_sim": has_sim,
        "generated_text": now.astimezone().strftime("%d/%m/%Y %H:%M"),
    }
