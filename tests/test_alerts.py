"""Alerts: device offline (ALRT-01), out of range (ALRT-02), stale sensor (ALRT-03), list and acknowledge (ALRT-04).

The last test of the module runs a real server with the watchdog and the real simulator process,
so it stays at the end of the file.
"""
import asyncio
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app import alerts, control, models
from backend.app.db import make_engine
from backend.app.main import SyncRequest
from backend.app.models import Alert, Device, Event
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
