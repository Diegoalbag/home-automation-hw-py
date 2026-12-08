"""A labelled day of demonstration history for the charts, history and report (RPT-04).

CLI: python -m backend.app.demo_history [--hours N]

Every row written here has source 'demo' and every alert is resolved, so the app shows it as
"simulado" and it can never block a real alert. Running it again replaces only the earlier demo
rows (one transaction under an advisory lock); rows from the board, the simulator or the app are
never deleted or changed. Needs only DATABASE_URL.
"""
import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import delete, func, insert, select, text

from shared import engine as rule_engine

from . import alerts, control, records
from .db import make_engine, make_sessionmaker
from .models import Alert, Event, Reading, Sensor
from .seed import DEVICE_NAME

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

STEP_S = 30
DEFAULT_HOURS = 24
MAX_HOURS = 168
DEMO_LOCK_KEY = 7220303
SOURCE = "demo"

# Where inside the window the demo breaks happen, and how long they last.
OUTAGES = ((0.30, 180), (0.75, 60))  # (fraction of the window, seconds)
STALE_AT = (0.55, 120)

DAY_START_MIN = 7 * 60  # bright from 07:00 ...
DAY_END_MIN = 19 * 60 + 30  # ... to 19:30, with 30-minute ramps on both sides
RAMP_MIN = 30


def _first_threshold(config, sensor_id, role=None):
    """Threshold of the first condition on this sensor; role None looks in require and trigger."""
    roles = ("require", "trigger") if role is None else (role,)
    for room in config.get("rooms", []):
        for r in roles:
            for c in (room.get("auto") or {}).get(r, []):
                if c["sensor_id"] == sensor_id:
                    return c["threshold"]
    return None


def _daylight(minute):
    """0 at night, 1 in full day, linear 30-minute ramps (minute = minutes since local midnight)."""
    if DAY_START_MIN <= minute <= DAY_END_MIN:
        return 1.0
    if DAY_START_MIN - RAMP_MIN < minute < DAY_START_MIN:
        return (minute - (DAY_START_MIN - RAMP_MIN)) / RAMP_MIN
    if DAY_END_MIN < minute < DAY_END_MIN + RAMP_MIN:
        return 1.0 - (minute - DAY_END_MIN) / RAMP_MIN
    return 0.0


def _candidate(sensor, config, t, rng, digital_rank=0):
    """One candidate value for one sensor at local time `t`.

    digital_rank is the sensor's ordinal among the digital sensors by id: the first (the PIR) gets the
    evening presence profile, any later digital sensor (none in the current config) a rare 0/1 profile."""
    driver = sensor["driver"]
    if driver == "adc":
        thr = _first_threshold(config, sensor["id"])
        thr = 1000 if thr is None else thr
        local = t.astimezone()
        light = _daylight(local.hour * 60 + local.minute + local.second / 60.0)
        level = 0.5 + 1.1 * light  # dark 0.5 x the threshold, bright 1.6 x
        return thr * level * (1.0 + rng.uniform(-0.015, 0.015))
    if driver == "digital" and digital_rank > 0:
        return 1.0 if rng.random() < 0.03 else 0.0
    if driver == "digital":
        hour = t.astimezone().hour
        p = 0.20 if 18 <= hour < 23 else 0.02
        return 1.0 if rng.random() < p else 0.0
    if driver == "hcsr04":
        max_cm = (sensor.get("params") or {}).get("max_cm", 200)
        thr = _first_threshold(config, sensor["id"], "trigger")
        if thr is not None and rng.random() < 0.03:
            return float(thr - 2)
        return float(max_cm)
    return 0.0


def _payload(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False)


def generate(config, end, hours=DEFAULT_HOURS, step_s=STEP_S, seed=7):
    """The demo rows for [end - hours, end] as {readings, events, alerts, candidates}. Pure and deterministic.

    One candidate per sensor per step is kept only when records.should_store says so against that
    sensor's last kept row, the same rule live data goes through. The rule engine of the device
    (shared/engine.py) runs on every step to produce the 'light' events."""
    rng = random.Random(seed)
    start = end - timedelta(hours=hours)
    window_s = hours * 3600.0
    sensors = sorted(config["sensors"], key=lambda s: s["id"])
    rooms = sorted(config["rooms"], key=lambda r: r["id"])
    states = {r["id"]: rule_engine.new_state() for r in rooms}
    light_on = {r["id"]: False for r in rooms}

    outages = [(start + timedelta(seconds=window_s * f), start + timedelta(seconds=window_s * f + d)) for f, d in OUTAGES]
    digital_ids = [s["id"] for s in sensors if s["driver"] == "digital"]
    stale_sensor = next((s for s in sensors if s["driver"] == "digital"), None)
    stale = None
    if stale_sensor is not None:
        s0 = start + timedelta(seconds=window_s * STALE_AT[0])
        stale = (s0, s0 + timedelta(seconds=STALE_AT[1]))

    readings, events = [], []
    last = {}  # sensor id -> (value, ts) of the last kept row
    candidates = {s["id"]: 0 for s in sensors}

    steps = int(window_s // step_s)
    for i in range(steps + 1):
        t = start + timedelta(seconds=i * step_s)
        if any(a <= t < b for a, b in outages):
            continue
        values = {}
        for s in sensors:
            if stale is not None and s is stale_sensor and stale[0] <= t < stale[1]:
                continue
            rank = digital_ids.index(s["id"]) if s["driver"] == "digital" else 0
            value = _candidate(s, config, t, rng, rank)
            values[s["id"]] = value
            candidates[s["id"]] += 1
            prev_value, prev_ts = last.get(s["id"], (None, None))
            if records.should_store(prev_value, prev_ts, value, t, s.get("deadband", 0) or 0):
                last[s["id"]] = (value, t)
                readings.append({"sensor_id": s["id"], "value": value, "ts": t, "source": SOURCE})
        now_ms = int((t - start).total_seconds() * 1000)
        for r in rooms:
            on, reason = rule_engine.evaluate(r, values, states[r["id"]], now_ms)
            if on != light_on[r["id"]]:
                light_on[r["id"]] = on
                events.append(
                    {
                        "ts": t,
                        "type": "light",
                        "room_id": r["id"],
                        "sensor_id": None,
                        "payload_json": _payload({"on": on, "reason": reason}),
                        "source": SOURCE,
                    }
                )

    alert_rows = []
    for a, b in outages:
        silent = alerts.OFFLINE_TIMEOUT_DEFAULT_S
        alert_rows.append(
            {
                "ts": a,
                "type": "device_offline",
                "severity": "critical",
                "room_id": None,
                "sensor_id": None,
                "message": "Dispositivo %s desconectado: sin señal desde hace %d s" % (DEVICE_NAME, silent),
                "value": None,
                "status": "resolved",
                "resolved_at": b,
                "source": SOURCE,
            }
        )
        for when, kind in ((a, "device_offline"), (b, "device_online")):
            events.append(
                {
                    "ts": when,
                    "type": kind,
                    "room_id": None,
                    "sensor_id": None,
                    "payload_json": _payload({"device": DEVICE_NAME}),
                    "source": SOURCE,
                }
            )
    if stale is not None:
        alert_rows.append(
            {
                "ts": stale[0],
                "type": "sensor_stale",
                "severity": "warning",
                "room_id": stale_sensor.get("room_id"),
                "sensor_id": stale_sensor["id"],
                "message": "%s sin lecturas desde hace %d s" % (stale_sensor["name"], alerts.OFFLINE_TIMEOUT_DEFAULT_S),
                "value": None,
                "status": "resolved",
                "resolved_at": stale[1],
                "source": SOURCE,
            }
        )
    events.sort(key=lambda e: e["ts"])  # stable: same-time events keep their creation order
    alert_rows.sort(key=lambda a: a["ts"])
    return {"readings": readings, "events": events, "alerts": alert_rows, "candidates": candidates}


def write(session, data):
    """Replace the demo rows with `data` in one transaction. Returns the counts written.

    Only rows whose source is 'demo' are deleted; the advisory lock keeps two seeders from
    interleaving their delete and insert."""
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": DEMO_LOCK_KEY})
    session.execute(delete(Reading).where(Reading.source == SOURCE))
    session.execute(delete(Event).where(Event.source == SOURCE))
    session.execute(delete(Alert).where(Alert.source == SOURCE))
    if data["readings"]:
        session.execute(insert(Reading), data["readings"])
    if data["events"]:
        session.execute(insert(Event), data["events"])
    if data["alerts"]:
        session.execute(insert(Alert), data["alerts"])
    session.commit()
    return {"readings": len(data["readings"]), "events": len(data["events"]), "alerts": len(data["alerts"])}


def _hours(text_value):
    try:
        value = int(text_value)
    except ValueError:
        value = 0
    if not 1 <= value <= MAX_HOURS:
        raise argparse.ArgumentTypeError("--hours debe estar entre 1 y %d" % MAX_HOURS)
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m backend.app.demo_history")
    parser.add_argument(
        "--hours",
        type=_hours,
        default=DEFAULT_HOURS,
        help="horas de historia a generar, de 1 a %d (por defecto %d)" % (MAX_HOURS, DEFAULT_HOURS),
    )
    args = parser.parse_args(argv)
    if not os.environ.get("DATABASE_URL", ""):
        print("Falta DATABASE_URL: defínelo en .env (ver .env.example)", file=sys.stderr)
        raise SystemExit(2)

    engine = make_engine()
    try:
        with make_sessionmaker(engine)() as session:
            if session.scalar(select(func.count()).select_from(Sensor)) == 0:
                print("La base no tiene sensores: ejecuta primero python -m backend.app.seed", file=sys.stderr)
                raise SystemExit(2)
            config = control.build_device_config(session)
            end = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=1)
            counts = write(session, generate(config, end, hours=args.hours))
    finally:
        engine.dispose()
    print(
        "Historial de demostración: %d lecturas, %d eventos, %d alertas (origen demo, rotulado «simulado»)"
        % (counts["readings"], counts["events"], counts["alerts"])
    )


if __name__ == "__main__":
    main()
