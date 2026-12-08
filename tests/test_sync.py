"""Device loop against the real PostgreSQL test database: simulator, sync endpoint, service layer."""
import asyncio
import http.client
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app import control
from backend.app.db import make_engine
from backend.app.main import SyncRequest
from backend.app.models import Alert, Device, Event, Reading, Room, Sensor
from backend.app.seed import load_config
from firmware import httpmini
from tests.conftest import TEST_TOKEN

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "simulator.py"
GOOD = {"X-Device-Token": TEST_TOKEN}

_spec = importlib.util.spec_from_file_location("simulator", TOOL)
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)

ALL_SIM_LINES = []  # every line any in-process simulator run printed (D-13 check)


class Recorder:
    def __init__(self):
        self.lines = []  # (monotonic time, text)

    def __call__(self, line):
        self.lines.append((time.monotonic(), line))
        ALL_SIM_LINES.append(line)

    def texts(self):
        return [t for _, t in self.lines]


def _sync(body_over=None, headers=GOOD):
    body = {"device_id": "casa-sala", "config_version": 1, "uptime_ms": 10}
    body.update(body_over or {})
    return body, headers


def _post_raw(host, port, body, headers):
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        conn.request("POST", "/api/device/sync", json.dumps(body), dict(headers, **{"Content-Type": "application/json"}))
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, raw
    finally:
        conn.close()


def _thread_sessions(url):
    engine = make_engine(url)
    return engine, sessionmaker(engine, expire_on_commit=False)


def _device(session):
    return control.authenticate_device(session, "casa-sala", TEST_TOKEN)


def _req(**over):
    base = {"device_id": "casa-sala", "config_version": 1}
    base.update(over)
    return SyncRequest.model_validate(base)


# ------------------------------------------------------------------ tracer

def test_simulator_follows_manual_switch(backend_server, db_url, db_session):
    host, port = backend_server
    rec = Recorder()
    change = {}

    def flip():
        time.sleep(2.0)
        engine, Session = _thread_sessions(db_url)
        try:
            with Session() as s:
                control.set_room_mode(s, 1, "manual")
                control.set_manual_on(s, 1, True)
            change["t"] = time.monotonic()
        finally:
            engine.dispose()

    th = threading.Thread(target=flip)
    th.start()
    stats = asyncio.run(sim.run(host, port, TEST_TOKEN, period_s=40.0, seconds=6.0, out=rec))
    th.join()

    assert stats["syncs_ok"] >= 3
    follow = [t for t, line in rec.lines if line == "sim light 1 1 manual"]
    assert follow, rec.texts()
    assert min(follow) - change["t"] <= 2.5

    db_session.rollback()
    snap = control.snapshot(db_session)
    room = snap["rooms"][0]
    assert room["light_on"] is True
    assert room["light_reason"] == "manual"
    assert snap["device"]["source"] == "sim"
    assert snap["device"]["online"] is True
    assert snap["device"]["applied_version"] == snap["device"]["config_version"] == 3


def test_versions_strictly_increase_and_simulator_ends_on_the_last(backend_server, db_url):
    host, port = backend_server
    versions = []

    def flip():
        time.sleep(0.5)
        engine, Session = _thread_sessions(db_url)
        try:
            with Session() as s:
                versions.append(control.set_room_mode(s, 1, "manual"))
                versions.append(control.set_manual_on(s, 1, True))
                versions.append(control.set_manual_on(s, 1, False))
                versions.append(control.set_manual_on(s, 1, True))
        finally:
            engine.dispose()

    th = threading.Thread(target=flip)
    th.start()
    stats = asyncio.run(sim.run(host, port, TEST_TOKEN, period_s=40.0, seconds=3.5, out=Recorder()))
    th.join()
    assert versions == sorted(set(versions)) and len(versions) == 4
    assert versions == [2, 3, 4, 5]
    assert stats["cfg_version"] == versions[-1]


# ------------------------------------------------------------ sync endpoint

def test_config_built_from_database_equals_seed_document(db_session):
    assert control.build_device_config(db_session) == load_config()


def test_stale_version_gets_full_document_under_3500_bytes(backend_server, db_url):
    host, port = backend_server
    for sent in (0, 99):  # older and newer both differ from the server's version
        body, headers = _sync({"config_version": sent})
        status, raw = _post_raw(host, port, body, headers)
        assert status == 200
        obj = json.loads(raw)
        assert obj["config_version"] == 1
        assert set(obj["config"]) == set(load_config())
        assert obj["config"] == load_config()
        assert len(raw) < 3500
    body, headers = _sync({"config_version": 1})
    status, raw = _post_raw(host, port, body, headers)
    assert status == 200 and b'"config"' not in raw


def test_sync_rejects_unknown_device_missing_and_wrong_token(backend_server, db_url):
    host, port = backend_server
    assert _post_raw(host, port, *_sync({"device_id": "otra"}))[0] == 401
    assert _post_raw(host, port, *_sync(headers={}))[0] == 401
    assert _post_raw(host, port, *_sync(headers={"X-Device-Token": "mal"}))[0] == 401


def test_sync_stores_reported_state_and_marks_source(backend_server, db_session):
    host, port = backend_server
    body, headers = _sync(
        {
            "sim": True,
            "readings": [{"sensor_id": 1, "value": 12345.0, "age_ms": 1500}],
            "lights": [{"room_id": 1, "on": True, "reason": "auto:trigger"}],
        }
    )
    assert _post_raw(host, port, body, headers)[0] == 200
    db_session.rollback()
    snap = control.snapshot(db_session)
    assert snap["device"]["source"] == "sim" and snap["device"]["online"] is True
    sensor = next(s for s in snap["sensors"] if s["id"] == 1)
    assert sensor["value"] == 12345.0 and sensor["age_s"] in (1, 2)
    assert snap["rooms"][0]["light_on"] is True
    body["sim"] = False
    assert _post_raw(host, port, body, headers)[0] == 200
    db_session.rollback()
    assert control.snapshot(db_session)["device"]["source"] == "board"


# ------------------------------------------------------------- record_sync

def _row_state(session):
    session.expire_all()
    dev = session.scalar(select(Device))
    sensors = [(s.id, s.last_value) for s in session.scalars(select(Sensor).order_by(Sensor.id))]
    rooms = [(r.id, r.light_on, r.light_reason) for r in session.scalars(select(Room).order_by(Room.id))]
    return (dev.online, dev.applied_version, sensors, rooms)


def _count_rows(session):
    return [session.scalar(select(func.count()).select_from(t)) for t in (Reading, Event, Alert)]


def test_record_sync_empty_lists_update_only_the_device_row(db_session):
    now = datetime.now(timezone.utc)
    device = _device(db_session)
    before = _row_state(db_session)
    control.record_sync(db_session, device, _req(), now)
    db_session.commit()
    after = _row_state(db_session)
    assert after[2:] == before[2:]
    assert after[0] is True
    assert db_session.scalar(select(Device.last_seen_at)) == now


def test_null_value_keeps_previous_last_value_and_unknown_ids_are_ignored(db_session):
    now = datetime.now(timezone.utc)
    device = _device(db_session)
    control.record_sync(db_session, device, _req(readings=[{"sensor_id": 1, "value": 7.5, "age_ms": 0}]), now)
    db_session.commit()
    control.record_sync(
        db_session,
        device,
        _req(
            readings=[
                {"sensor_id": 1, "value": None, "age_ms": 0},
                {"sensor_id": 999, "value": 1.0, "age_ms": 0},
            ],
            lights=[{"room_id": 999, "on": True, "reason": "manual"}],
        ),
        now,
    )
    db_session.commit()
    assert db_session.scalar(select(Sensor.last_value).where(Sensor.id == 1)) == 7.5
    assert db_session.scalar(select(Room.light_on)) is None


def test_identical_syncs_add_rows_only_once(db_session):
    device = _device(db_session)
    body = _req(
        readings=[{"sensor_id": 1, "value": 100.0, "age_ms": 200}, {"sensor_id": 2, "value": 1.0, "age_ms": 0}],
        lights=[{"room_id": 1, "on": True, "reason": "auto:trigger"}],
        events=[{"type": "boot", "age_ms": 0}],
    )
    t1 = datetime.now(timezone.utc)
    control.record_sync(db_session, device, body, t1)
    db_session.commit()
    first = _row_state(db_session)
    rows_after_first = _count_rows(db_session)
    # two readings, device_online + light + dev_boot events, no alert
    assert rows_after_first == [2, 3, 0]
    seen1 = db_session.scalar(select(Device.last_seen_at))
    at1 = db_session.scalar(select(Sensor.last_at).where(Sensor.id == 1))
    t2 = t1 + timedelta(seconds=3)
    control.record_sync(db_session, device, _req(**{**body.model_dump(), "events": []}), t2)
    db_session.commit()
    assert _row_state(db_session) == first
    assert db_session.scalar(select(Device.last_seen_at)) == t2 != seen1
    assert db_session.scalar(select(Sensor.last_at).where(Sensor.id == 1)) == at1 + timedelta(seconds=3)
    assert _count_rows(db_session) == rows_after_first


# --------------------------------------------------- mode, manual and bumps

def test_noop_changes_return_none_and_keep_version(db_session):
    assert control.set_room_mode(db_session, 1, "auto") is None
    assert control.get_config_version(db_session) == 1
    assert control.set_room_mode(db_session, 1, "manual") == 2
    assert control.set_manual_on(db_session, 1, False) is None
    assert control.set_room_mode(db_session, 1, "manual") is None
    assert control.get_config_version(db_session) == 2
    assert control.set_manual_on(db_session, 1, True) == 3
    assert control.set_manual_on(db_session, 1, True) is None
    assert control.get_config_version(db_session) == 3


def test_manual_on_in_auto_and_bad_inputs_are_refused(db_session):
    with pytest.raises(ValueError, match="Cambia la habitación a Manual primero"):
        control.set_manual_on(db_session, 1, True)
    with pytest.raises(ValueError):
        control.set_room_mode(db_session, 1, "Manual")
    with pytest.raises(control.RoomNotFound):
        control.set_room_mode(db_session, 99, "manual")
    with pytest.raises(control.RoomNotFound):
        control.set_manual_on(db_session, 99, True)
    assert control.get_config_version(db_session) == 1


def test_twenty_bumps_from_two_threads_end_exactly_twenty_higher(db_url):
    engine, Session = _thread_sessions(db_url)
    try:
        with Session() as s:
            start = control.get_config_version(s)
        errors = []

        def work():
            try:
                with Session() as s:
                    for _ in range(10):
                        control.bump_config_version(s)
                        s.commit()
            except Exception as e:  # pragma: no cover - surfaced below
                errors.append(e)

        threads = [threading.Thread(target=work) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
        with Session() as s:
            end = control.get_config_version(s)
        assert end == start + 20 and isinstance(end, int)
    finally:
        engine.dispose()


def test_snapshot_online_boundary(db_session):
    t0 = datetime.now(timezone.utc)
    device = _device(db_session)
    control.record_sync(db_session, device, _req(), t0)
    db_session.commit()
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=4.9))["device"]["online"] is True
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=5.0))["device"]["online"] is False
    # the stored column is never consulted: it still says online
    assert db_session.scalar(select(Device.online)) is True
    fresh = control.snapshot(db_session, now=t0 + timedelta(seconds=30))["device"]
    assert fresh["online"] is False and fresh["age_s"] == 30


# ---------------------------------------------------------------- simulator

def test_outage_window_then_recovers_without_restart(backend_server, db_url):
    host, port = backend_server
    rec = Recorder()
    stats = asyncio.run(sim.run(host, port, TEST_TOKEN, period_s=2.0, outage=(1.0, 1.5), seconds=4.0, out=rec))
    texts = rec.texts()
    assert "sim sin red" in texts and "sim red ok" in texts
    i, j = texts.index("sim sin red"), texts.index("sim red ok")
    assert i < j
    assert any(t.startswith("sim light ") for t in texts[i:j]), texts
    assert stats["syncs_ok"] >= 3 and stats["net_fail"] == 0


def test_report_validates_against_syncrequest():
    cfg = load_config()
    cfg["version"] = 0
    state = sim.new_state(cfg, 0)
    for sid, v in sim.sim_values(cfg, 1.0, 40.0).items():
        state["values"][sid] = (v, 900)
    report = sim.make_report(state, "casa-sala", 1000)
    parsed = SyncRequest.model_validate(report)
    assert parsed.sim is True
    assert {r.sensor_id for r in parsed.readings} == {1, 2}
    assert report["events"] == [{"type": "boot", "age_ms": 0}]


def test_sim_values_follow_the_config_thresholds():
    cfg = load_config()
    thr = cfg["rooms"][0]["auto"]["trigger"][0]["threshold"]
    low = sim.sim_values(cfg, 0.0, 40.0)
    high = sim.sim_values(cfg, 20.0, 40.0)
    assert set(low) == {1, 2} and set(high) == {1, 2}
    assert low[1] == pytest.approx(0.5 * thr) and high[1] == pytest.approx(1.5 * thr)  # 0.5x and 1.5x
    assert low[2] == 1.0  # PIR in quarter 0
    mid = sim.sim_values(cfg, 12.0, 40.0)  # phase 0.3: past the PIR's quarter
    assert set(mid) == {1, 2} and mid[2] == 0.0
    assert high[2] == 0.0


def test_simulator_without_token_exits_2():
    env = dict(os.environ, DEVICE_TOKEN="")
    proc = subprocess.run(
        [sys.executable, str(TOOL), "--seconds", "1"], env=env, capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 2
    assert "Falta DEVICE_TOKEN" in proc.stderr


def test_simulator_never_prints_the_token():
    assert ALL_SIM_LINES, "run after the simulator tests"
    assert not any(TEST_TOKEN in line for line in ALL_SIM_LINES)


def test_httpmini_sync_roundtrip_still_matches_contract(backend_server, db_url):
    host, port = backend_server
    status, obj = asyncio.run(httpmini.request(host, port, "POST", "/api/device/sync", _sync()[0], GOOD))
    assert status == 200 and obj["config_version"] == 1
