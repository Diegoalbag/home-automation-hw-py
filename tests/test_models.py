"""Model tests against the REAL PostgreSQL test database (casa_test), never SQLite.

TEST_DATABASE_URL comes from the git-ignored env file (loaded in conftest.py). A missing
URL fails the run instead of skipping it. Nothing here prints or asserts on the URL.
"""
import hashlib
import json
import os

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from backend.app import seed as seed_mod
from backend.app.db import make_engine, make_sessionmaker
from backend.app.models import Alert, Base, Device, Event, Room, Rule, Sensor, Setting, User

NINE = {"users", "devices", "rooms", "sensors", "rules", "settings", "readings", "events", "alerts"}


def assert_test_database(url, main_url):
    """Refuse to drop tables anywhere but a *_test database different from the main one."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise ValueError("la base de datos de pruebas debe terminar en _test")
    main_name = make_url(main_url).database if main_url else None
    if main_name and name == main_name:
        raise ValueError("la base de datos de pruebas no puede ser la de la aplicación")


@pytest.fixture
def pg_engine():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Falta TEST_DATABASE_URL: defínelo en .env (ver .env.example)")
    assert_test_database(url, os.environ.get("DATABASE_URL", ""))
    engine = make_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(pg_engine):
    with make_sessionmaker(pg_engine)() as s:
        yield s


@pytest.fixture
def config():
    return seed_mod.load_config()


@pytest.fixture
def seeded(session, config):
    seed_mod.seed(session, config, "test-token")
    return session


def test_create_all_makes_nine_tables(pg_engine):
    assert set(inspect(pg_engine).get_table_names()) == NINE


def test_engine_is_postgresql_psycopg(pg_engine):
    assert pg_engine.dialect.name == "postgresql"
    assert pg_engine.dialect.driver == "psycopg"
    assert pg_engine.dialect.server_version_info >= (18,)


def test_make_engine_rejects_non_postgres_url(monkeypatch):
    with pytest.raises(ValueError):
        make_engine("mysql+pymysql://u:p@localhost/x")
    with pytest.raises(ValueError):
        make_engine("sqlite:///x.db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        make_engine()


def test_guard_refuses_non_test_database():
    with pytest.raises(ValueError):
        assert_test_database("postgresql+psycopg://u:p@localhost:5432/casa", "")
    with pytest.raises(ValueError):
        assert_test_database(
            "postgresql+psycopg://u:p@localhost:5432/casa_test", "postgresql+psycopg://u:p@localhost:5432/casa_test"
        )
    assert_test_database(
        "postgresql+psycopg://u:p@localhost:5432/casa_test", "postgresql+psycopg://u:p@localhost:5432/casa"
    )


def test_fk_violation_raises(session):
    session.add(Event(type="x", room_id=999))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_one_open_alert_per_type_and_source(seeded):
    s = seeded

    def alert(status):
        return Alert(type="sensor_fault", sensor_id=1, room_id=1, message="m", status=status)

    s.add(alert("open"))
    s.commit()
    s.add(alert("open"))
    with pytest.raises(IntegrityError):
        s.commit()
    s.rollback()
    s.add(alert("acknowledged"))
    with pytest.raises(IntegrityError):
        s.commit()
    s.rollback()
    # Another type or another sensor is a different source: allowed.
    s.add(Alert(type="threshold_high", sensor_id=1, room_id=1, message="m"))
    s.add(Alert(type="sensor_fault", sensor_id=2, room_id=1, message="m"))
    s.commit()
    # Once the first one is resolved, a new open one is allowed.
    first = s.scalars(select(Alert).where(Alert.type == "sensor_fault", Alert.sensor_id == 1)).one()
    first.status = "resolved"
    s.commit()
    s.add(alert("open"))
    s.commit()


def test_check_constraints(seeded):
    s = seeded
    bad = [
        Rule(room_id=1, sensor_id=1, role="require", op="!=", threshold=1),
        Rule(room_id=1, sensor_id=1, role="other", op="<", threshold=1),
        Room(name="Otra", device_id=s.scalar(select(Device.id)), mode="x"),
    ]
    for obj in bad:
        s.add(obj)
        with pytest.raises(IntegrityError):
            s.commit()
        s.rollback()


def test_seed_sala(seeded, config):
    s = seeded
    assert s.scalar(select(Device.name)) == "casa-sala"
    room = s.scalars(select(Room)).one()
    assert room.name == "Sala"
    assert room.light_pin == config["rooms"][0]["light"]["pin"]
    drivers = {x.driver for x in s.scalars(select(Sensor))}
    assert drivers == {"adc", "digital"}
    obstacle = s.get(Sensor, 3)
    assert obstacle.driver == "digital" and obstacle.pin == 14
    assert json.loads(obstacle.params_json)["invert"] is True
    rules = s.scalars(select(Rule).order_by(Rule.role, Rule.position)).all()
    assert [(r.role, r.position) for r in rules] == [("require", 0), ("trigger", 0), ("trigger", 1)]
    settings = {x.key: x.value for x in s.scalars(select(Setting))}
    assert settings["config_version"] == "1"
    assert settings["sync_ms"] == "1000"


def test_seed_round_trips_config_document(seeded, config):
    s = seeded
    for c in config["sensors"]:
        row = s.get(Sensor, c["id"])
        assert row.room_id == c["room_id"]
        assert row.name == c["name"]
        assert row.unit == c["unit"]
        assert row.driver == c["driver"]
        assert row.pin == c["pin"]
        assert row.poll_ms == c["poll_ms"]
        assert row.deadband == c["deadband"]
        assert json.loads(row.params_json) == c["params"]
    for r in config["rooms"]:
        row = s.get(Room, r["id"])
        assert row.name == r["name"]
        assert row.light_pin == r["light"]["pin"]
        assert row.light_active_high == r["light"]["active_high"]
        assert row.mode == r["mode"]
        assert row.manual_on == r["manual_on"]
        assert row.default_on == r["default_on"]
        assert row.hold_s == r["auto"]["hold_s"]
        assert row.min_on_s == r["auto"]["min_on_s"]
        assert row.min_off_s == r["auto"]["min_off_s"]
        for role in ("require", "trigger"):
            rows = s.scalars(
                select(Rule).where(Rule.room_id == r["id"], Rule.role == role).order_by(Rule.position)
            ).all()
            assert len(rows) == len(r["auto"][role])
            for rule, c in zip(rows, r["auto"][role]):
                assert rule.sensor_id == c["sensor_id"]
                assert rule.op == c["op"]
                assert rule.threshold == c["threshold"]
                assert rule.hysteresis == c["hyst"]


def test_seed_advances_id_sequences(seeded):
    s = seeded
    max_room = max(s.scalars(select(Room.id)))
    max_sensor = max(s.scalars(select(Sensor.id)))
    device_id = s.scalar(select(Device.id))
    room = Room(name="Cocina", device_id=device_id)
    sensor = Sensor(name="Nuevo", driver="adc", device_id=device_id)
    s.add_all([room, sensor])
    s.commit()
    assert room.id > max_room
    assert sensor.id > max_sensor


def test_device_token_stored_hashed(seeded):
    token_hash = seeded.scalar(select(Device.token_hash))
    assert token_hash == hashlib.sha256(b"test-token").hexdigest()
    assert token_hash != "test-token"


def test_users_table_has_hash_only(pg_engine):
    cols = {c["name"] for c in inspect(pg_engine).get_columns("users")}
    assert "password_hash" in cols
    assert "password" not in cols
    User  # imported to make the model part of the guarantee


def test_seed_is_idempotent(seeded, config):
    s = seeded
    assert seed_mod.seed(s, config, "test-token") is False
    assert len(s.scalars(select(Device)).all()) == 1
    assert len(s.scalars(select(Rule)).all()) == 3
    assert len(s.scalars(select(Sensor)).all()) == 3


def test_seed_requires_device_token_and_database_url(monkeypatch):
    monkeypatch.delenv("DEVICE_TOKEN", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:1/none")
    with pytest.raises(SystemExit) as e:
        seed_mod.main([])
    assert e.value.code == 2
    monkeypatch.setenv("DEVICE_TOKEN", "x")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit) as e:
        seed_mod.main([])
    assert e.value.code == 2
