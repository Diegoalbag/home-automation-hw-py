"""Alerts: device offline (ALRT-01), out of range (ALRT-02), stale sensor (ALRT-03), list and acknowledge (ALRT-04).

The last test of the module runs a real server with the watchdog and the real simulator process,
so it stays at the end of the file.
"""
import asyncio
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app import alerts, control, models
from backend.app import seed as seed_module
from backend.app.db import make_engine
from backend.app.main import SyncRequest
from backend.app.models import Alert, Device, Event, Sensor, Setting, User
from tests.conftest import TEST_TOKEN

ROOT = Path(__file__).resolve().parents[1]
SIMULATOR = ROOT / "tools" / "simulator.py"

OFFLINE_TIMEOUT_S = alerts.OFFLINE_TIMEOUT_DEFAULT_S
WATCHDOG_INTERVAL_S = alerts.WATCHDOG_INTERVAL_S
SYNC_S = 1.0
SIM_START_S = 3.0
HARNESS_SLACK_S = 2.0


def _device(session):
    return control.authenticate_device(session, "casa-sala", TEST_TOKEN)


def _req(**over):
    base = {"device_id": "casa-sala", "config_version": 1}
    base.update(over)
    return SyncRequest.model_validate(base)


def _sync(session, now, **over):
    control.record_sync(session, _device(session), _req(**over), now)
    session.commit()


def _active(session, type="device_offline"):
    session.expire_all()
    return list(
        session.scalars(select(Alert).where(Alert.type == type, Alert.status.in_(("open", "acknowledged"))))
    )


def _count(session, model, **where):
    stmt = select(func.count()).select_from(model)
    for key, value in where.items():
        stmt = stmt.where(getattr(model, key) == value)
    session.expire_all()
    return session.scalar(stmt)


# ------------------------------------------------------------------ ALRT-01: device offline

def test_offline_boundary_opens_at_exactly_the_timeout(db_session):
    t0 = datetime.now(timezone.utc)
    # a device that never synced never gets an alert
    assert alerts.check_device_offline(db_session, t0 + timedelta(hours=1)) is None
    db_session.commit()
    assert _count(db_session, Alert) == 0

    _sync(db_session, t0)
    assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=14.9)) is None
    db_session.commit()
    assert _count(db_session, Alert) == 0
    assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=15.0)) == "opened"
    db_session.commit()
    active = _active(db_session)
    assert len(active) == 1
    assert active[0].severity == "critical" and active[0].status == "open"
    assert "casa-sala" in active[0].message


def test_offline_alert_is_single_and_resolves_on_return(db_session):
    t0 = datetime.now(timezone.utc)
    _sync(db_session, t0)
    results = []
    for i in range(5):
        results.append(alerts.check_device_offline(db_session, t0 + timedelta(seconds=20 + i)))
        db_session.commit()
    assert results == ["opened", None, None, None, None]
    assert _count(db_session, Alert, type="device_offline") == 1
    assert _count(db_session, Event, type="device_offline") == 1

    online_before = _count(db_session, Event, type="device_online")
    _sync(db_session, t0 + timedelta(seconds=30))
    alert = db_session.scalar(select(Alert).where(Alert.type == "device_offline"))
    db_session.refresh(alert)
    assert alert.status == "resolved" and alert.resolved_at is not None
    assert _count(db_session, Event, type="device_online") == online_before + 1

    # a later outage is a new occurrence, a second row
    assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=60)) == "opened"
    db_session.commit()
    assert _count(db_session, Alert, type="device_offline") == 2
    assert len(_active(db_session)) == 1


def test_watchdog_enabled_by_default():
    assert alerts.watchdog_enabled({}) is True
    assert alerts.watchdog_enabled({"ALERT_WATCHDOG": "0"}) is False
    assert alerts.watchdog_enabled({"ALERT_WATCHDOG": "1"}) is True


def test_a_failing_watchdog_tick_is_logged_and_the_loop_goes_on(monkeypatch, caplog):
    calls = []

    def flaky(sessions):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")

    monkeypatch.setattr(alerts, "check_once", flaky)

    async def run():
        task = asyncio.create_task(alerts.watchdog(None, interval_s=0.01))
        await asyncio.sleep(0.3)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    with caplog.at_level("ERROR"):
        asyncio.run(run())
    assert len(calls) >= 3  # the first raised, at least 2 later ticks happened
    assert any("boom" in (r.exc_text or "") for r in caplog.records)


def test_upgrade_schema_adds_source_to_an_old_table(db_url):
    engine = make_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE readings DROP COLUMN source"))
            conn.execute(text("INSERT INTO readings (sensor_id, value, ts) VALUES (1, 5, now())"))
        models.upgrade_schema(engine)
        models.upgrade_schema(engine)
        assert "source" in {c["name"] for c in inspect(engine).get_columns("readings")}
        with engine.begin() as conn:
            assert conn.execute(text("SELECT source FROM readings")).scalars().all() == ["board"]
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO readings (sensor_id, value, source) VALUES (1, 5, 'otro')"))
        for table in ("readings", "events", "alerts"):
            assert "source" in {c["name"] for c in inspect(engine).get_columns(table)}
    finally:
        engine.dispose()


def test_alert_page_lists_the_active_alert_in_spanish(logged_client, db_session):
    t0 = datetime.now(timezone.utc)
    _sync(db_session, t0)
    assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=20)) == "opened"
    db_session.commit()
    page = logged_client.get("/alertas")
    assert page.status_code == 200
    assert "Dispositivo desconectado" in page.text and "Abierta" in page.text


# ------------------------------------------------------------------ ALRT-02: out of range

def _limits(session, sensor_id, lo, hi):
    sensor = session.get(Sensor, sensor_id)
    sensor.valid_min, sensor.valid_max = lo, hi
    session.commit()


def _reading(sensor_id, value):
    return {"sensor_id": sensor_id, "value": value, "age_ms": 0}


def _all(session, type=None):
    session.expire_all()
    stmt = select(Alert).order_by(Alert.id)
    if type is not None:
        stmt = stmt.where(Alert.type == type)
    return list(session.scalars(stmt))


def test_out_of_range_opens_one_alert_and_an_in_range_value_resolves_it(db_session):
    t0 = datetime.now(timezone.utc)
    _limits(db_session, 1, 0, 100)
    _sync(db_session, t0, readings=[_reading(1, 100.0)])
    assert _all(db_session, "out_of_range") == []  # the bound itself is in range
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 100.001)])
    rows = _all(db_session, "out_of_range")
    assert len(rows) == 1
    a = rows[0]
    assert a.value == 100.001 and a.sensor_id == 1 and a.status == "open" and a.severity == "warning"
    assert "Luminosidad" in a.message and "raw" not in a.message and "fuera de rango" in a.message and "0 a 100" in a.message
    _sync(db_session, t0 + timedelta(seconds=2), readings=[_reading(1, 50.0)])
    assert [r.status for r in _all(db_session, "out_of_range")] == ["resolved"]


def test_equal_bounds_allow_only_that_exact_value(db_session):
    t0 = datetime.now(timezone.utc)
    _limits(db_session, 1, 10, 10)
    statuses = []
    for i, value in enumerate([10.0, 9.999, 10.0, 10.001]):
        _sync(db_session, t0 + timedelta(seconds=i), readings=[_reading(1, value)])
        statuses.append([r.status for r in _all(db_session, "out_of_range")])
    assert statuses == [[], ["open"], ["resolved"], ["resolved", "open"]]


def test_null_value_and_missing_bounds_never_alert_or_resolve(db_session):
    t0 = datetime.now(timezone.utc)
    _limits(db_session, 1, None, 100)
    _sync(db_session, t0, readings=[_reading(1, -1e9)])  # no lower limit
    assert _all(db_session, "out_of_range") == []
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 100.5)])
    assert [r.status for r in _all(db_session, "out_of_range")] == ["open"]
    _sync(db_session, t0 + timedelta(seconds=2), readings=[_reading(1, None)])  # null changes nothing
    assert [r.status for r in _all(db_session, "out_of_range")] == ["open"]
    _limits(db_session, 1, None, None)
    _sync(db_session, t0 + timedelta(seconds=3), readings=[_reading(1, 1e12)])
    assert len(_all(db_session, "out_of_range")) == 1  # both bounds null: nothing new


def test_readings_of_one_sync_are_processed_in_list_order(db_session):
    t0 = datetime.now(timezone.utc)
    _limits(db_session, 1, 0, 100)
    _sync(db_session, t0, readings=[_reading(1, 150.0), _reading(1, 50.0)])
    assert [r.status for r in _all(db_session, "out_of_range")] == ["resolved"]
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 50.0), _reading(1, 150.0)])
    assert [r.status for r in _all(db_session, "out_of_range")] == ["resolved", "open"]


def test_message_uses_one_decimal_with_a_comma_but_the_value_is_raw(db_session):
    db_session.get(Sensor, 1).unit = "cm"
    _limits(db_session, 1, 0.5, 100.5)
    _sync(db_session, datetime.now(timezone.utc), readings=[_reading(1, 100.74)])
    a = _all(db_session, "out_of_range")[0]
    assert a.value == 100.74
    assert "100,7 cm" in a.message and "válido de 0,5 a 100,5" in a.message


# ------------------------------------------------------------------ ALRT-03: sensor without data

def test_a_sensor_that_stops_reporting_goes_stale_at_exactly_the_timeout(db_session):
    t0 = datetime.now(timezone.utc)
    _sync(db_session, t0, readings=[_reading(1, 1000.0), _reading(2, 1.0)])
    for i in range(1, 15):
        _sync(db_session, t0 + timedelta(seconds=i), readings=[_reading(1, 1000.0)])
    assert _all(db_session, "sensor_stale") == []  # 14 s of silence
    _sync(db_session, t0 + timedelta(seconds=15), readings=[_reading(1, 1000.0)])
    rows = _all(db_session, "sensor_stale")
    assert len(rows) == 1 and rows[0].sensor_id == 2 and "Movimiento" in rows[0].message
    _sync(db_session, t0 + timedelta(seconds=16), readings=[_reading(1, 1000.0)])
    assert len(_all(db_session, "sensor_stale")) == 1  # one active alert, not one per sync
    _sync(db_session, t0 + timedelta(seconds=17), readings=[_reading(2, 1.0)])
    assert [r.status for r in _all(db_session, "sensor_stale")] == ["resolved"]


def test_a_sensor_that_never_reported_counts_from_the_device_coming_online(db_session):
    t0 = datetime.now(timezone.utc)
    for i in range(15):
        _sync(db_session, t0 + timedelta(seconds=i))
    assert _all(db_session, "sensor_stale") == []
    _sync(db_session, t0 + timedelta(seconds=15))
    assert sorted(r.sensor_id for r in _all(db_session, "sensor_stale")) == [1, 2]


def test_disabled_sensors_never_go_stale_and_disabling_resolves_the_alert(db_session):
    t0 = datetime.now(timezone.utc)
    db_session.get(Sensor, 2).enabled = False
    db_session.commit()
    for i in range(16):
        _sync(db_session, t0 + timedelta(seconds=i), readings=[_reading(1, 1000.0)])
    assert _all(db_session, "sensor_stale") == []
    db_session.get(Sensor, 2).enabled = True
    db_session.commit()
    _sync(db_session, t0 + timedelta(seconds=16), readings=[_reading(1, 1000.0)])
    assert len(_active(db_session, "sensor_stale")) == 1
    db_session.get(Sensor, 2).enabled = False
    db_session.commit()
    _sync(db_session, t0 + timedelta(seconds=17), readings=[_reading(1, 1000.0)])
    assert _active(db_session, "sensor_stale") == []


# ------------------------------------------------------------------ ALRT-04: list, filter, acknowledge, dedupe

def _add_alert(session, status, ts=None, **over):
    values = dict(type="out_of_range", message="m", status=status, ts=ts or datetime.now(timezone.utc))
    values.update(over)
    alert = Alert(**values)
    session.add(alert)
    session.commit()
    return alert


def test_status_filters(db_session):
    base = datetime.now(timezone.utc)
    _add_alert(db_session, "open", base, sensor_id=1)
    _add_alert(db_session, "acknowledged", base, sensor_id=2)
    _add_alert(db_session, "resolved", base, room_id=1)

    def names(estado):
        return sorted(a.status for a in alerts.list_alerts(db_session, estado))

    assert names("activas") == ["acknowledged", "open"]
    assert names("abiertas") == ["open"]
    assert names("reconocidas") == ["acknowledged"]
    assert names("resueltas") == ["resolved"]
    assert names("todas") == ["acknowledged", "open", "resolved"]
    with pytest.raises(ValueError, match="Estado no válido"):
        alerts.list_alerts(db_session, "otro")


def test_alert_page_filter_and_invalid_filter(logged_client, db_session):
    _add_alert(db_session, "open", sensor_id=1, message="una alerta abierta")
    _add_alert(db_session, "resolved", sensor_id=2, message="una alerta resuelta")
    default = logged_client.get("/alertas").text
    assert "una alerta abierta" in default and "una alerta resuelta" not in default
    assert "una alerta resuelta" in logged_client.get("/alertas?estado=resueltas").text
    both = logged_client.get("/alertas?estado=todas").text
    assert "una alerta abierta" in both and "una alerta resuelta" in both
    for label in ("Activas", "Abiertas", "Reconocidas", "Resueltas", "Todas"):
        assert label in default
    bad = logged_client.get("/alertas?estado=otro")
    assert bad.status_code == 400 and "Estado no válido" in bad.text


def test_empty_filter_says_there_are_no_alerts(logged_client):
    assert "No hay alertas con este estado" in logged_client.get("/alertas?estado=resueltas").text


def test_acknowledge_keeps_the_alert_active_and_a_second_one_is_a_noop(db_session):
    user = User(username="ana", password_hash="x")
    db_session.add(user)
    alert = _add_alert(db_session, "open", sensor_id=1)
    now = datetime.now(timezone.utc)
    assert alerts.acknowledge(db_session, alert.id, user.id, now) is True
    db_session.refresh(alert)
    assert alert.status == "acknowledged" and alert.acknowledged_by == user.id and alert.acknowledged_at == now
    assert [a.id for a in alerts.list_alerts(db_session, "activas")] == [alert.id]
    assert alerts.acknowledge(db_session, alert.id, user.id, now + timedelta(seconds=5)) is False
    db_session.refresh(alert)
    assert alert.acknowledged_at == now
    resolved = _add_alert(db_session, "resolved", sensor_id=2)
    with pytest.raises(ValueError, match="La alerta ya está resuelta"):
        alerts.acknowledge(db_session, resolved.id, user.id, now)
    with pytest.raises(alerts.AlertNotFound):
        alerts.acknowledge(db_session, 99999, user.id, now)


def test_acknowledged_alert_is_not_resolved_while_its_condition_lasts(db_session):
    user = User(username="ana", password_hash="x")
    db_session.add(user)
    t0 = datetime.now(timezone.utc)
    _sync(db_session, t0)
    assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=20)) == "opened"
    db_session.commit()
    alert = _active(db_session)[0]
    alerts.acknowledge(db_session, alert.id, user.id, t0 + timedelta(seconds=21))
    for i in range(3):
        assert alerts.check_device_offline(db_session, t0 + timedelta(seconds=22 + i)) is None
        db_session.commit()
    rows = _all(db_session, "device_offline")
    assert [r.status for r in rows] == ["acknowledged"]
    assert [a.id for a in alerts.list_alerts(db_session)] == [alert.id]
    _sync(db_session, t0 + timedelta(seconds=30))  # the device returns: the system resolves it
    assert [r.status for r in _all(db_session, "device_offline")] == ["resolved"]


def test_acknowledge_route(logged_client, db_session):
    alert = _add_alert(db_session, "open", sensor_id=1)
    r = logged_client.post("/alertas/%d/reconocer" % alert.id, data={"estado": "abiertas"})
    assert r.status_code == 303 and r.headers["location"] == "/alertas?estado=abiertas"
    db_session.refresh(alert)
    assert alert.status == "acknowledged" and alert.acknowledged_by is not None
    assert "Reconocida" in logged_client.get("/alertas").text
    done = _add_alert(db_session, "resolved", sensor_id=2)
    r = logged_client.post("/alertas/%d/reconocer" % done.id)
    assert r.status_code == 400 and "La alerta ya está resuelta" in r.text
    r = logged_client.post("/alertas/99999/reconocer")
    assert r.status_code == 404 and "Alerta no encontrada" in r.text
    assert logged_client.get("/alertas/%d/reconocer" % alert.id).status_code == 405


def test_acknowledge_route_needs_a_session(client, db_session):
    alert = _add_alert(db_session, "open", sensor_id=1)
    r = client.post("/alertas/%d/reconocer" % alert.id)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    db_session.refresh(alert)
    assert alert.status == "open"


def test_open_alert_page_has_a_reconocer_button_only_for_open_alerts(logged_client, db_session):
    a = _add_alert(db_session, "open", sensor_id=1)
    b = _add_alert(db_session, "acknowledged", sensor_id=2, acknowledged_at=datetime.now(timezone.utc))
    page = logged_client.get("/alertas").text
    assert "/alertas/%d/reconocer" % a.id in page and "/alertas/%d/reconocer" % b.id not in page
    assert "Reconocer" in page


def test_one_active_alert_per_type_and_source(db_session):
    t0 = datetime.now(timezone.utc)
    _limits(db_session, 1, 0, 100)
    _limits(db_session, 2, 0, 100)
    _sync(db_session, t0, readings=[_reading(1, 150.0)])
    _sync(db_session, t0 + timedelta(seconds=1), readings=[_reading(1, 160.0)])
    assert len(_all(db_session, "out_of_range")) == 1  # two triggers, one active alert
    alert = _all(db_session, "out_of_range")[0]
    user = User(username="ana", password_hash="x")
    db_session.add(user)
    db_session.commit()
    alerts.acknowledge(db_session, alert.id, user.id, t0)
    _sync(db_session, t0 + timedelta(seconds=2), readings=[_reading(1, 170.0)])
    assert len(_all(db_session, "out_of_range")) == 1  # acknowledged still blocks a duplicate
    _sync(db_session, t0 + timedelta(seconds=3), readings=[_reading(1, 50.0)])
    _sync(db_session, t0 + timedelta(seconds=4), readings=[_reading(1, 150.0)])
    assert [r.status for r in _all(db_session, "out_of_range")] == ["resolved", "open"]
    _sync(db_session, t0 + timedelta(seconds=5), readings=[_reading(2, 5000.0)])  # another sensor
    assert sorted(r.sensor_id for r in _active(db_session, "out_of_range")) == [1, 2]


def test_equal_timestamps_are_listed_by_id_descending(db_session):
    ts = datetime.now(timezone.utc)
    ids = [
        _add_alert(db_session, "open", ts, sensor_id=1).id,
        _add_alert(db_session, "open", ts, sensor_id=2).id,
        _add_alert(db_session, "open", ts, sensor_id=1, type="sensor_stale").id,  # other type: the unique index holds
    ]
    assert [a.id for a in alerts.list_alerts(db_session)] == sorted(ids, reverse=True)
    older = _add_alert(db_session, "open", ts - timedelta(seconds=1), room_id=1)
    assert alerts.list_alerts(db_session)[-1].id == older.id


def test_offline_check_and_sync_race_leave_no_alert_after_the_last_sync(db_url):
    engines = [make_engine(db_url) for _ in range(3)]
    Sessions = [sessionmaker(e, expire_on_commit=False) for e in engines]
    errors = []

    def checker():
        try:
            with Sessions[0]() as s:
                for _ in range(30):
                    alerts.check_device_offline(s, datetime.now(timezone.utc) + timedelta(seconds=20))
                    s.commit()
        except Exception as e:
            errors.append(e)

    def syncer():
        try:
            with Sessions[1]() as s:
                device = control.authenticate_device(s, "casa-sala", TEST_TOKEN)
                for _ in range(30):
                    control.record_sync(s, device, _req(), datetime.now(timezone.utc))
                    s.commit()
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=checker), threading.Thread(target=syncer)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        with Sessions[2]() as s:
            device = control.authenticate_device(s, "casa-sala", TEST_TOKEN)
            control.record_sync(s, device, _req(), datetime.now(timezone.utc))
            s.commit()
            assert _active(s) == []
            for a in _all(s, "device_offline"):
                assert a.status == "resolved" and a.resolved_at >= a.ts
    finally:
        for e in engines:
            e.dispose()


# ------------------------------------------------------------------ seed

def test_fresh_seed_sets_valid_ranges_by_driver_and_the_offline_timeout(db_session):
    sensors = {s.id: s for s in db_session.scalars(select(Sensor))}
    assert (sensors[1].valid_min, sensors[1].valid_max) == (0, 65535)  # adc
    assert (sensors[2].valid_min, sensors[2].valid_max) == (0, 1)  # digital
    assert 3 not in sensors  # the Sala has two sensors (DEC-12)
    assert db_session.scalar(select(Setting.value).where(Setting.key == "offline_timeout_s")) == "15"


def test_seed_upgrade_flag_needs_only_the_database_url(db_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.delenv("DEVICE_TOKEN", raising=False)
    before = None
    engine = make_engine(db_url)
    try:
        with engine.begin() as conn:
            before = conn.execute(text("SELECT count(*) FROM sensors")).scalar()
    finally:
        engine.dispose()
    seed_module.main(["--upgrade"])
    assert "Esquema actualizado" in capsys.readouterr().out
    engine = make_engine(db_url)
    try:
        with engine.begin() as conn:
            assert conn.execute(text("SELECT count(*) FROM sensors")).scalar() == before
    finally:
        engine.dispose()


# ------------------------------------------------------------------ tracer, real server and simulator (keep last)

def _spawn_simulator(port):
    env = dict(os.environ, DEVICE_TOKEN=TEST_TOKEN)
    return subprocess.Popen(
        [sys.executable, str(SIMULATOR), "--host", "127.0.0.1", "--port", str(port), "--seconds", "120"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _poll(sessions, check, timeout_s, step_s=0.2):
    """Poll `check(session)` on fresh sessions; returns (value, seconds waited) or (None, waited)."""
    start = time.monotonic()
    while True:
        with sessions() as s:
            value = check(s)
        waited = time.monotonic() - start
        if value:
            return value, waited
        if waited >= timeout_s:
            return None, waited
        time.sleep(step_s)


def test_simulator_silence_opens_one_offline_alert_and_return_resolves_it(watchdog_server):
    _, port = watchdog_server
    engine = make_engine(os.environ["TEST_DATABASE_URL"])
    Session = sessionmaker(engine, expire_on_commit=False)
    sims = []
    try:
        sims.append(_spawn_simulator(port))
        seen, _ = _poll(Session, lambda s: s.scalar(select(Device.last_seen_at)), 15)
        assert seen is not None, "the simulator never synced"
        time.sleep(2.0)  # a few syncs, so the silence clearly starts at the kill
        sims[0].kill()
        sims[0].wait(timeout=5)
        t_kill = time.monotonic()

        budget = OFFLINE_TIMEOUT_S + WATCHDOG_INTERVAL_S + HARNESS_SLACK_S
        alert, _ = _poll(Session, lambda s: (_active(s) or [None])[0], budget + 2)
        waited = time.monotonic() - t_kill
        assert alert is not None, "no offline alert after %.1f s" % waited
        assert waited <= budget, "alert took %.1f s, budget %.1f s" % (waited, budget)
        with Session() as s:
            last_seen = s.scalar(select(Device.last_seen_at))
        assert (alert.ts - last_seen).total_seconds() >= OFFLINE_TIMEOUT_S
        assert alert.severity == "critical" and alert.source == "sim"

        time.sleep(3 * WATCHDOG_INTERVAL_S)
        with Session() as s:
            assert _count(s, Alert, type="device_offline") == 1
            assert len(_active(s)) == 1
            online_before = _count(s, Event, type="device_online")

        sims.append(_spawn_simulator(port))
        resolved, waited = _poll(
            Session,
            lambda s: s.scalar(select(Alert).where(Alert.type == "device_offline", Alert.status == "resolved")),
            SIM_START_S + SYNC_S + HARNESS_SLACK_S + 2,
        )
        assert resolved is not None and resolved.resolved_at is not None
        assert waited <= SIM_START_S + SYNC_S + HARNESS_SLACK_S, "resolution took %.1f s" % waited
        time.sleep(2.5)  # more syncs must not add more device_online events
        with Session() as s:
            assert _count(s, Event, type="device_online") == online_before + 1
            assert _active(s) == []
    finally:
        for sim in sims:
            sim.kill()
            sim.wait(timeout=5)
        engine.dispose()
