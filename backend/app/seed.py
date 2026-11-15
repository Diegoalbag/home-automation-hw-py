"""Seed the database from the config document (shared/sala_config.json).

CLI: python -m backend.app.seed [--reset]   (needs DATABASE_URL and DEVICE_TOKEN)
Only sha256(DEVICE_TOKEN) is stored, never the token itself.
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import func, select, text

from .db import make_engine, make_sessionmaker
from .models import Base, Device, Room, Rule, Sensor, Setting

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "shared" / "sala_config.json"

# Secrets live in the git-ignored env file at the repo root; values already in the
# process environment win (load_dotenv does not override by default).
load_dotenv(ROOT / ".env")

DEVICE_NAME = "casa-sala"


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _rule_rows(room_id, auto):
    rows = []
    for role in ("require", "trigger"):
        for position, c in enumerate(auto.get(role, [])):
            rows.append(
                Rule(
                    room_id=room_id,
                    sensor_id=c["sensor_id"],
                    role=role,
                    op=c["op"],
                    threshold=c["threshold"],
                    hysteresis=c.get("hyst", 0),
                    position=position,
                )
            )
    return rows


def seed(session, config, device_token):
    """Insert the device, rooms, sensors, rules and settings. Idempotent."""
    names = [r["name"] for r in config["rooms"]]
    if session.scalar(select(Room.id).where(Room.name.in_(names)).limit(1)) is not None:
        return False
    device = Device(name=DEVICE_NAME, token_hash=hashlib.sha256(device_token.encode()).hexdigest())
    session.add(device)
    session.flush()
    for r in config["rooms"]:
        auto = r.get("auto") or {}
        light = r.get("light") or {}
        session.add(
            Room(
                id=r["id"],
                name=r["name"],
                device_id=device.id,
                light_pin=light.get("pin"),
                light_active_high=light.get("active_high", True),
                mode=r.get("mode", "auto"),
                manual_on=r.get("manual_on", False),
                default_on=r.get("default_on", False),
                hold_s=auto.get("hold_s", 25),
                min_on_s=auto.get("min_on_s", 3),
                min_off_s=auto.get("min_off_s", 1),
            )
        )
    session.flush()
    for s in config["sensors"]:
        session.add(
            Sensor(
                id=s["id"],
                room_id=s.get("room_id"),
                device_id=device.id,
                name=s["name"],
                unit=s.get("unit"),
                driver=s["driver"],
                pin=s.get("pin"),
                poll_ms=s.get("poll_ms", 200),
                deadband=s.get("deadband", 0),
                params_json=json.dumps(s.get("params", {}), sort_keys=True),
            )
        )
    session.flush()
    for r in config["rooms"]:
        session.add_all(_rule_rows(r["id"], r.get("auto") or {}))
    session.add(Setting(key="config_version", value=str(config["version"])))
    session.add(Setting(key="sync_ms", value=str(config["sync_ms"])))
    session.flush()
    # Rooms and sensors went in with the config's explicit ids: move their id sequences
    # past them, or the next insert without an id would collide with id 1.
    for table in ("rooms", "sensors"):
        session.execute(
            text(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), (SELECT max(id) FROM {table}))")
        )
    session.commit()
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m backend.app.seed")
    parser.add_argument("--reset", action="store_true", help="borra todas las tablas antes de sembrar")
    args = parser.parse_args(argv)

    token = os.environ.get("DEVICE_TOKEN", "")
    if not token:
        print("Falta DEVICE_TOKEN: defínelo en .env o en el entorno", file=sys.stderr)
        raise SystemExit(2)
    if not os.environ.get("DATABASE_URL", ""):
        print("Falta DATABASE_URL: defínelo en .env (ver .env.example)", file=sys.stderr)
        raise SystemExit(2)

    config = load_config()
    engine = make_engine()
    try:
        if args.reset:
            print("Reiniciando el esquema: se borran todas las tablas")
            Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with make_sessionmaker(engine)() as session:
            seed(session, config, token)
            rooms = session.scalar(select(func.count()).select_from(Room))
            sensors = session.scalar(select(func.count()).select_from(Sensor))
            rules = session.scalar(select(func.count()).select_from(Rule))
            version = session.scalar(select(Setting.value).where(Setting.key == "config_version"))
        print(f"Sembrado: 1 dispositivo, {rooms} habitación(es), {sensors} sensores, {rules} reglas, config_version={version}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
