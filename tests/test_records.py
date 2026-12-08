"""Stored readings and events (DATA-01, DATA-02) and the live timeline (LIVE-04) on the real test database."""
import json
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app import control, records
from backend.app.db import make_engine
from backend.app.main import SyncRequest
from backend.app.models import Event, Reading, Sensor, User
from tests.conftest import TEST_TOKEN

PASSWORD = "contraseña-larga"


def _device(session):
    return control.authenticate_device(session, "casa-sala", TEST_TOKEN)


def _req(**over):
    base = {"device_id": "casa-sala", "config_version": 1}
    base.update(over)
    return SyncRequest.model_validate(base)


def _reading(sensor_id, value, age_ms=0):
    return {"sensor_id": sensor_id, "value": value, "age_ms": age_ms}


def _sync(session, now, **over):
    control.record_sync(session, _device(session), _req(**over), now)
    session.commit()


def _rows(session, sensor_id=None):
    session.expire_all()
    stmt = select(Reading).order_by(Reading.ts, Reading.id)
    if sensor_id is not None:
        stmt = stmt.where(Reading.sensor_id == sensor_id)
    return list(session.scalars(stmt))


def _events(session, type=None):
    session.expire_all()
    stmt = select(Event).order_by(Event.id)
    if type is not None:
        stmt = stmt.where(Event.type == type)
    return list(session.scalars(stmt))


def _user(session, name="ana"):
    user = User(username=name, password_hash="x")
    session.add(user)
    session.commit()
    return user


# ------------------------------------------------------------------ DATA-01: downsampled readings

def test_should_store_is_a_pure_rule():
    t0 = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
    assert records.should_store(None, None, 5.0, t0, 0) is True
    assert records.should_store(10.0, t0, 10.0, t0 + timedelta(seconds=9.9), 0) is False
    assert records.should_store(10.0, t0, 10.0, t0 + timedelta(seconds=10), 0) is True
    assert records.should_store(10.0, t0, 10.5, t0 + timedelta(seconds=1), 0.5) is False
    assert records.should_store(10.0, t0, 10.6, t0 + timedelta(seconds=1), 0.5) is True


def test_sixty_constant_syncs_store_exactly_six_rows(db_session):
    t0 = datetime.now(timezone.utc)
    for i in range(60):
        control.record_sync(db_session, _device(db_session), _req(readings=[_reading(1, 12000.0)]), t0 + timedelta(seconds=i))
    db_session.commit()
    rows = _rows(db_session, 1)
    assert len(rows) == 6
    assert [(r.ts - t0).total_seconds() for r in rows] == [0, 10, 20, 30, 40, 50]
    assert {r.source for r in rows} == {"board"}


def test_a_change_of_exactly_the_deadband_is_not_stored_but_one_more_is(db_session):
    t0 = datetime.now(timezone.utc)
    assert db_session.get(Sensor, 1).deadband == 500
    _sync(db_session, t0, readings=[_reading(1, 1000.0)])
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 1500.0)])  # |change| == deadband
    assert len(_rows(db_session, 1)) == 1
    _sync(db_session, t0 + timedelta(seconds=2), readings=[_reading(1, 1501.0)])  # deadband + 1
    assert [r.value for r in _rows(db_session, 1)] == [1000.0, 1501.0]
    # sensor 2 has deadband 0: any change is stored at once, a repeat is not
    _sync(db_session, t0, readings=[_reading(2, 0.0)])
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(2, 0.0)])
    _sync(db_session, t0 + timedelta(seconds=2), readings=[_reading(2, 1.0)])
    assert [r.value for r in _rows(db_session, 2)] == [0.0, 1.0]


def test_null_unknown_and_disabled_sensors_store_nothing_and_sim_is_marked(db_session):
    t0 = datetime.now(timezone.utc)
    db_session.get(Sensor, 2).enabled = False
    db_session.commit()
    _sync(db_session, t0, readings=[_reading(1, None), _reading(999, 5.0), _reading(2, 1.0)])
    assert _rows(db_session) == []
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 1000.0)], sim=True)
    rows = _rows(db_session)
    assert [(r.sensor_id, r.source) for r in rows] == [(1, "sim")]


# ------------------------------------------------------------------ DATA-02: events with server timestamps

def test_light_event_only_when_the_reported_state_changes(db_session):
    t0 = datetime.now(timezone.utc)
    light = [{"room_id": 1, "on": True, "reason": "manual"}]
    _sync(db_session, t0, lights=light)
    events = _events(db_session, "light")
    assert len(events) == 1 and events[0].room_id == 1
    assert json.loads(events[0].payload_json) == {"on": True, "reason": "manual"}
    _sync(db_session, t0 + timedelta(seconds=1), lights=light)
    assert len(_events(db_session, "light")) == 1
    _sync(db_session, t0 + timedelta(seconds=2), lights=[{"room_id": 1, "on": False, "reason": "default"}])
    assert len(_events(db_session, "light")) == 2


def test_user_actions_add_events_with_the_user_and_refused_ones_add_none(db_session):
    user = _user(db_session)
    uid = user.id
    assert control.set_room_mode(db_session, 1, "manual", user_id=uid) is not None
    assert control.set_manual_on(db_session, 1, True, user_id=uid) is not None
    rule = control.snapshot(db_session)["rooms"][0]["rules"][0]
    assert control.update_rule(db_session, 1, rule["id"], str(rule["sensor_id"]), rule["op"], "12345", "0", user_id=uid)
    events = _events(db_session)
    assert [e.type for e in events] == ["mode", "config", "config"]
    assert {e.user_id for e in events} == {uid} and {e.source for e in events} == {"app"}
    assert [json.loads(e.payload_json).get("what") for e in events[1:]] == ["manual", "rule"]
    # no-op and refused calls add nothing
    assert control.set_room_mode(db_session, 1, "manual", user_id=uid) is None
    assert control.set_manual_on(db_session, 1, True, user_id=uid) is None
    with pytest.raises(ValueError):
        control.set_room_mode(db_session, 1, "otro", user_id=uid)
    with pytest.raises(ValueError):
        control.update_rule(db_session, 1, rule["id"], str(rule["sensor_id"]), rule["op"], "abc", "0", user_id=uid)
    assert len(_events(db_session)) == 3


def test_login_register_and_logout_add_events_without_secrets(client, db_session):
    r = client.post("/register", data={"username": "ana", "password": PASSWORD, "password2": PASSWORD})
    assert r.status_code == 303
    assert [e.type for e in _events(db_session)] == ["login"]
    client.post("/logout")
    client.post("/login", data={"username": "ana", "password": "mal-mal-mal"})  # failed: stores nothing
    assert client.post("/login", data={"username": "ana", "password": PASSWORD}).status_code == 303
    client.post("/logout")
    types = [e.type for e in _events(db_session)]
    assert types == ["login", "logout", "login", "logout"]
    user_id = db_session.scalar(select(User.id))
    for e in _events(db_session):
        assert e.user_id == user_id and e.source == "app"
        blob = (e.payload_json or "") + e.type
        assert PASSWORD not in blob and TEST_TOKEN not in blob and "ana" not in blob
    client.post("/logout")  # anonymous logout stores nothing
    assert len(_events(db_session)) == 4


def test_device_event_is_stored_as_dev_type_at_server_time_minus_age(db_session):
    t0 = datetime.now(timezone.utc)
    _sync(db_session, t0, events=[{"type": "boot", "age_ms": 2000}], sim=True)
    events = _events(db_session, "dev_boot")
    assert len(events) == 1
    assert events[0].ts == t0 - timedelta(seconds=2)
    assert events[0].source == "sim"


# ------------------------------------------------------------------ LIVE-04: the timeline

def test_activity_lists_newest_first_in_spanish_with_the_simulated_tag(logged_client, db_session):
    t0 = datetime.now(timezone.utc) - timedelta(seconds=30)
    _sync(db_session, t0, lights=[{"room_id": 1, "on": True, "reason": "manual"}], sim=True)
    control.set_room_mode(db_session, 1, "manual", user_id=db_session.scalar(select(User.id)))
    text = logged_client.get("/api/actividad").text
    assert 'id="timeline"' in text
    assert "Sala: luz encendida (modo Manual) · simulado" in text
    assert "Dispositivo casa-sala en línea · simulado" in text
    assert "demo inició sesión" in text
    assert "Sala: modo Manual (demo)" in text
    assert text.index("Sala: modo Manual (demo)") < text.index("Dispositivo casa-sala en línea")


def test_activity_is_capped_at_twenty_rows_and_empty_state_is_spanish(logged_client, db_session):
    for i in range(25):
        records.add_event(db_session, "dev_x%d" % i, source="board")
    db_session.commit()
    text = logged_client.get("/api/actividad").text
    assert text.count("<li") == 20
    assert "Evento del dispositivo: x24" in text


def test_activity_needs_a_session(client):
    assert client.get("/api/actividad").status_code == 401


def test_event_text_covers_every_type(db_session):
    rooms, sensors, users = {1: "Sala"}, {2: "Movimiento"}, {7: "ana"}

    def text(type, source="board", **kw):
        payload = kw.pop("payload", None)
        event = Event(type=type, source=source, payload_json=None if payload is None else json.dumps(payload), **kw)
        return records.event_text(event, rooms, sensors, users)

    assert text("light", room_id=1, payload={"on": False, "reason": "default"}) == "Sala: luz apagada (estado por defecto)"
    assert text("light", room_id=1, payload={"on": True, "reason": "auto:trigger"}) == "Sala: luz encendida (regla automática)"
    assert text("mode", room_id=1, user_id=7, payload={"mode": "auto"}) == "Sala: modo Auto (ana)"
    assert text("config", room_id=1, user_id=7, payload={"what": "manual", "on": True}) == "Sala: encendido manual pedido (ana)"
    assert text("config", room_id=1, user_id=7, payload={"what": "manual", "on": False}) == "Sala: apagado manual pedido (ana)"
    assert text("config", room_id=1, user_id=7, payload={"what": "rule"}) == "Sala: regla editada (ana)"
    assert text("config", sensor_id=2, user_id=7, payload={"what": "sensor"}) == "Sensor Movimiento editado (ana)"
    assert text("config", user_id=7, payload={"what": "settings"}) == "Ajustes globales cambiados (ana)"
    assert text("device_online", payload={"device": "casa-sala"}) == "Dispositivo casa-sala en línea"
    assert text("device_offline", payload={"device": "casa-sala"}) == "Dispositivo casa-sala desconectado"
    assert text("login", user_id=7) == "ana inició sesión"
    assert text("logout", user_id=7) == "ana cerró sesión"
    assert text("dev_boot") == "El dispositivo arrancó"
    assert text("dev_wifi") == "Evento del dispositivo: wifi"
    assert text("raro") == "Evento: raro"
    assert text("login", source="demo", user_id=7) == "ana inició sesión · simulado"
    assert records.source_label("board") == "placa" and records.source_label("sim") == "simulador"
    assert records.source_label("demo") == "simulado (demo)" and records.source_label("app") == "app"


def test_concurrent_writers_each_event_once_in_order(db_url):
    engine_a, engine_b = make_engine(db_url), make_engine(db_url)
    Session_a = sessionmaker(engine_a, expire_on_commit=False)
    Session_b = sessionmaker(engine_b, expire_on_commit=False)
    errors, mode_results = [], []

    def syncs():
        try:
            with Session_a() as s:
                device = control.authenticate_device(s, "casa-sala", TEST_TOKEN)
                for i in range(20):
                    body = _req(lights=[{"room_id": 1, "on": i % 2 == 0, "reason": "manual"}])
                    control.record_sync(s, device, body, datetime.now(timezone.utc))
                    s.commit()
        except Exception as e:  # surfaced below
            errors.append(e)

    def modes():
        try:
            with Session_b() as s:
                for i in range(20):
                    mode_results.append(control.set_room_mode(s, 1, "manual" if i % 2 == 0 else "auto"))
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=syncs), threading.Thread(target=modes)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    engine_a.dispose()
    try:
        assert errors == []
        with Session_b() as s:
            count = lambda type: s.scalar(select(func.count()).select_from(Event).where(Event.type == type))
            assert count("light") == 20
            assert count("mode") == len([v for v in mode_results if v is not None])
            shown = records.recent_events(s, limit=100)
            ids = [e["id"] for e in shown]
            assert len(ids) == len(set(ids))
            keys = [(e["ts"], e["id"]) for e in shown]
            assert keys == sorted(keys, reverse=True)
            assert len(shown) == s.scalar(select(func.count()).select_from(Event))
    finally:
        engine_b.dispose()
