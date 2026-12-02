"""The live dashboard: SSE stream, Auto/Manual controls, route protection (LIVE-01..03, CTRL-01, CTRL-02, AUTH-04).

The two end-to-end tests at the bottom run a real uvicorn server (`backend_server`) and the real
simulator process; they come last so nothing resets casa_test under the running server.
"""
import asyncio
import http.client
import http.cookiejar
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.app import control
from backend.app.main import app
from backend.app.models import Device, Room, Sensor, Setting
from backend.app.web import PUBLIC_PATHS, STREAM_INTERVAL_S, build_view, diff_view, live_events
from tests.conftest import TEST_TOKEN

ROOT = Path(__file__).resolve().parents[1]

# CTRL-02: the device follows within ~2 s (one 1 s sync plus a 0.1 s control tick, worst case ~1.1 s);
# the dashboard then sees it after the simulator's next 1 s report and one 1 s stream tick.
MANUAL_VISIBLE_S = 3.5
HARNESS_SLACK_S = 1.0
OFFLINE_BOUND_S = control.BADGE_OFFLINE_S + STREAM_INTERVAL_S + HARNESS_SLACK_S  # 7 s


def _version(session):
    session.rollback()
    return control.get_config_version(session)


# ------------------------------------------------------------------ live_events and diff_view

def _view(n, rooms=None, sensors=None, online=False):
    return {
        "server_time": "t%d" % n,
        "device": {"online": online, "age_text": "n=%d" % n, "badge_text": "x"},
        "rooms": rooms if rooms is not None else [
            {"id": 1, "mode": "auto", "light_on": None, "light_age_s": n, "reason_text": "r"},
            {"id": 2, "mode": "auto", "light_on": None, "light_age_s": n, "reason_text": "r"},
        ],
        "sensors": sensors if sensors is not None else [
            {"id": 1, "room_id": 1, "value": 5.0, "age_s": n},
            {"id": 2, "room_id": 1, "value": 7.0, "age_s": n},
        ],
    }


async def _collect(views, count):
    it = iter(views)
    last = [None]

    def load():
        try:
            last[0] = next(it)
        except StopIteration:
            pass
        return last[0]

    out = []
    gen = live_events(load, interval_s=0.01)
    try:
        async for ev in gen:
            out.append(ev)
            if len(out) == count:
                break
    finally:
        await gen.aclose()
    return out


def test_live_events_snapshot_first_then_ordered_deltas():
    changed_room = [
        {"id": 1, "mode": "auto", "light_on": None, "light_age_s": 2, "reason_text": "r"},
        {"id": 2, "mode": "manual", "light_on": None, "light_age_s": 2, "reason_text": "r"},
    ]
    changed_sensor = [
        {"id": 1, "room_id": 1, "value": 5.0, "age_s": 3},
        {"id": 2, "room_id": 1, "value": 9.0, "age_s": 3},
    ]
    views = [_view(1), _view(2, rooms=changed_room), _view(3, rooms=changed_room, sensors=changed_sensor)]
    events = asyncio.run(_collect(views, 3))
    assert [e["event"] for e in events] == ["snapshot", "delta", "delta"]
    snap = json.loads(events[0]["data"])
    assert snap["server_time"] == "t1" and [r["id"] for r in snap["rooms"]] == [1, 2]
    d1 = json.loads(events[1]["data"])
    assert d1["server_time"] == "t2" and "device" in d1
    assert [r["id"] for r in d1["rooms"]] == [2] and d1["sensors"] == []
    d2 = json.loads(events[2]["data"])
    assert d2["server_time"] == "t3" and d2["rooms"] == []
    assert [s["id"] for s in d2["sensors"]] == [2]


def test_delta_always_carries_the_device_block_even_when_nothing_else_changed():
    delta = diff_view(_view(1), _view(2))
    assert delta["device"]["age_text"] == "n=2"
    assert delta["rooms"] == [] and delta["sensors"] == []


def test_a_failing_tick_is_skipped_and_the_stream_goes_on():
    calls = []

    def load():
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("base de datos ocupada")
        return _view(len(calls))

    async def run():
        out = []
        gen = live_events(load, interval_s=0.01)
        try:
            async for ev in gen:
                out.append(ev["event"])
                if len(out) == 2:
                    break
        finally:
            await gen.aclose()
        return out

    assert asyncio.run(run()) == ["snapshot", "delta"]


# ------------------------------------------------------------------ build_view texts

def test_view_before_any_report_says_no_data(db_session):
    view = build_view(db_session)
    assert view["device"]["badge_text"] == "sin señal"
    assert view["device"]["age_text"] == "sin señal todavía"
    room = view["rooms"][0]
    assert room["light_text"] == "Sin datos" and room["reason_text"] == "Sin datos del dispositivo"
    assert room["mode_text"] == "Auto"
    assert all(s["value_text"] == "—" for s in view["sensors"])


def test_view_labels_the_simulator_and_formats_values(db_session):
    now = datetime.now(timezone.utc)
    device = db_session.scalar(select(Device))
    device.last_seen_at = now - timedelta(seconds=2)
    device.online = True
    room = db_session.get(Room, 1)
    room.light_on, room.light_reason, room.light_at = True, "manual", now
    for s in db_session.scalars(select(Sensor)):
        s.last_value = {1: 12000.0, 2: 1.0, 3: 12.5}[s.id]
        s.last_at = now
    source = db_session.get(Setting, "device_source")
    if source is None:
        db_session.add(Setting(key="device_source", value="sim"))
    else:
        source.value = "sim"
    db_session.commit()
    view = build_view(db_session, now)
    assert view["device"]["badge_text"] == "en línea (simulador)"
    assert view["device"]["age_text"] == "última señal hace 2 s"
    assert view["rooms"][0]["light_text"] == "Encendida" and view["rooms"][0]["reason_text"] == "Manual desde la app"
    texts = {s["id"]: s["value_text"] for s in view["sensors"]}
    assert texts == {1: "12000", 2: "1", 3: "12,5 cm"}


def test_online_comes_from_last_seen_not_from_the_column(db_session):
    device = db_session.scalar(select(Device))
    device.online = True
    device.last_seen_at = datetime.now(timezone.utc) - timedelta(seconds=30)
    db_session.commit()
    view = build_view(db_session)
    assert view["device"]["online"] is False and view["device"]["badge_text"] == "sin señal"


def test_light_text_never_follows_the_configured_mode(db_session):
    room = db_session.get(Room, 1)
    room.mode, room.manual_on = "manual", True
    db_session.commit()
    view = build_view(db_session)
    assert view["rooms"][0]["light_text"] == "Sin datos"
    assert view["rooms"][0]["reason_text"] == "Sin datos del dispositivo"
    assert view["rooms"][0]["mode_text"] == "Manual"


# ------------------------------------------------------------------ mode and manual routes

def test_mode_without_htmx_redirects_and_bumps_the_version(logged_client, db_session):
    before = _version(db_session)
    r = logged_client.post("/rooms/1/mode", data={"mode": "manual"})
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert _version(db_session) == before + 1


def test_mode_with_htmx_returns_the_card_partial(logged_client):
    r = logged_client.post("/rooms/1/mode", data={"mode": "manual"}, headers={"HX-Request": "true"})
    assert r.status_code == 200
    assert 'id="room-1"' in r.text and "<html" not in r.text
    assert 'data-mode="manual"' in r.text and "Encender" in r.text


def test_manual_switch_needs_manual_mode(logged_client, db_session):
    before = _version(db_session)
    r = logged_client.post("/rooms/1/manual", data={"on": "1"})
    assert r.status_code == 400 and "Cambia la habitación a Manual primero" in r.text
    assert _version(db_session) == before
    hx = logged_client.post("/rooms/1/manual", data={"on": "1"}, headers={"HX-Request": "true"})
    assert hx.status_code == 200 and "Cambia la habitación a Manual primero" in hx.text and 'id="room-1"' in hx.text


def test_manual_on_and_off_bump_once_each_and_repeat_is_a_noop(logged_client, db_session):
    logged_client.post("/rooms/1/mode", data={"mode": "manual"})
    base = _version(db_session)
    assert logged_client.post("/rooms/1/manual", data={"on": "1"}).status_code == 303
    assert _version(db_session) == base + 1
    assert logged_client.post("/rooms/1/manual", data={"on": "1"}).status_code == 303
    assert _version(db_session) == base + 1
    assert logged_client.post("/rooms/1/manual", data={"on": "0"}).status_code == 303
    assert _version(db_session) == base + 2


def test_unchanged_mode_returns_no_bump(logged_client, db_session):
    before = _version(db_session)
    assert logged_client.post("/rooms/1/mode", data={"mode": "auto"}).status_code == 303
    assert _version(db_session) == before


@pytest.mark.parametrize("bad", ["", "Manual", "on", "AUTO", " auto"])
def test_mode_accepts_exactly_auto_or_manual(logged_client, db_session, bad):
    before = _version(db_session)
    r = logged_client.post("/rooms/1/mode", data={"mode": bad})
    assert r.status_code == 400 and "Modo no válido" in r.text
    assert _version(db_session) == before


def test_empty_forms_answer_400_with_the_version_unchanged(logged_client, db_session):
    before = _version(db_session)
    r = logged_client.post("/rooms/1/mode")
    assert r.status_code == 400 and "Modo no válido" in r.text
    logged_client.post("/rooms/1/mode", data={"mode": "manual"})
    r = logged_client.post("/rooms/1/manual")
    assert r.status_code == 400
    assert _version(db_session) == before + 1  # only the valid switch to Manual


def test_unknown_room_answers_404(logged_client, db_session):
    before = _version(db_session)
    for path, data in (("/rooms/999/mode", {"mode": "manual"}), ("/rooms/999/manual", {"on": "1"})):
        r = logged_client.post(path, data=data)
        assert r.status_code == 404 and "Habitación no encontrada" in r.text
        hx = logged_client.post(path, data=data, headers={"HX-Request": "true"})
        assert hx.status_code == 404 and "Habitación no encontrada" in hx.text
    assert _version(db_session) == before


def test_dashboard_page_has_the_live_hooks(logged_client):
    page = logged_client.get("/").text
    for needle in ('id="dev-badge"', 'id="dev-age"', 'id="room-1"', 'id="room-1-light"', 'id="room-1-reason"',
                   'id="room-1-mode"', 'id="sensor-1-value"', "/static/dashboard.js", "hx-post"):
        assert needle in page, needle
    assert "Sin datos del dispositivo" in page


def test_api_state_includes_the_spanish_texts(logged_client):
    data = logged_client.get("/api/state").json()
    assert data["device"]["badge_text"] == "sin señal"
    assert data["rooms"][0]["reason_text"] == "Sin datos del dispositivo"


# ------------------------------------------------------------------ AUTH-04 over the final route set

def _swept_routes():
    """Every (method, path) the app serves. FastAPI 0.16x keeps included routers lazy, so
    app.routes does not list them; the generated schema does, through the public method."""
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            yield method.upper(), path


def test_every_route_outside_the_public_ones_needs_a_session(client):
    swept = 0
    for method, path in _swept_routes():
        if path in PUBLIC_PATHS:
            continue
        url = path.replace("{room_id}", "1").replace("{rule_id}", "1")
        r = client.request(method, url)
        assert r.status_code in (303, 401), (method, path, r.status_code)
        if r.status_code == 303:
            assert r.headers["location"] == "/login", (method, path)
        swept += 1
    assert swept >= 5


def test_state_changing_routes_are_post_only(client):
    for method, path in _swept_routes():
        if path in PUBLIC_PATHS or path in ("/", "/api/state", "/api/stream"):
            continue
        assert method == "POST", (method, path)
    # and a GET on a control route is not a thing
    assert client.get("/rooms/1/mode").status_code in (404, 405)


def test_stream_without_a_session_is_401(client):
    r = client.get("/api/stream")
    assert r.status_code == 401


# ------------------------------------------------------------------ end to end against the real server

class Stream:
    """An SSE connection read by a thread; events arrive on a queue as (name, parsed json)."""

    def __init__(self, host, port, cookie):
        self.conn = http.client.HTTPConnection(host, port, timeout=10)
        self.conn.request("GET", "/api/stream", headers={"Cookie": cookie, "Accept": "text/event-stream"})
        self.resp = self.conn.getresponse()
        assert self.resp.status == 200
        self.q = queue.Queue()
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        name, data = None, []
        try:
            while True:
                line = self.resp.readline()
                if not line:
                    break
                line = line.decode("utf-8").rstrip("\r\n")
                if line.startswith(":"):
                    continue
                if line == "":
                    if name is not None and data:
                        self.q.put((name, json.loads("\n".join(data))))
                    name, data = None, []
                elif line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
        except Exception:
            pass

    def next(self, timeout):
        return self.q.get(timeout=timeout)

    def until(self, predicate, within_s):
        """The first event satisfying `predicate`, or None after `within_s` seconds."""
        deadline = time.monotonic() + within_s
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                ev = self.q.get(timeout=left)
            except queue.Empty:
                return None
            if predicate(ev):
                return ev

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


def _register(host, port):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    name = "u" + uuid.uuid4().hex[:10]
    form = urllib.parse.urlencode({"username": name, "password": "contraseña-larga", "password2": "contraseña-larga"})
    opener.open("http://%s:%d/register" % (host, port), form.encode()).read()
    cookie = "; ".join("%s=%s" % (c.name, c.value) for c in jar)
    assert "casa_session" in cookie
    return opener, cookie


def _post(opener, host, port, path, **fields):
    return opener.open("http://%s:%d%s" % (host, port, path), urllib.parse.urlencode(fields).encode()).read()


def _room1_light(ev):
    return [r for r in ev[1].get("rooms", []) if r["id"] == 1]


def test_stream_follows_simulator_and_manual_switch(backend_server):
    host, port = backend_server
    opener, cookie = _register(host, port)
    stream = Stream(host, port, cookie)
    env = dict(os.environ, DEVICE_TOKEN=TEST_TOKEN)
    sim = None
    try:
        name, snap = stream.next(10)
        assert name == "snapshot" and snap["device"]["badge_text"] == "sin señal"
        assert [r["id"] for r in snap["rooms"]] == [1] and [s["id"] for s in snap["sensors"]] == [1, 2, 3]

        sim = subprocess.Popen(
            [sys.executable, str(ROOT / "tools" / "simulator.py"), "--host", host, "--port", str(port), "--seconds", "40"],
            cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        online = stream.until(lambda ev: ev[1]["device"]["online"], 15)
        assert online is not None, "el simulador no apareció en línea"
        assert "simulador" in online[1]["device"]["badge_text"]
        assert online[1]["device"]["age_text"].startswith("última señal hace")

        t0 = time.monotonic()
        _post(opener, host, port, "/rooms/1/mode", mode="manual")
        _post(opener, host, port, "/rooms/1/manual", on="1")

        def lit_by_manual(ev):
            return any(r["light_on"] is True and r["light_reason"] == "manual" for r in _room1_light(ev))

        seen = stream.until(lit_by_manual, MANUAL_VISIBLE_S + 0.5)
        assert seen is not None, "la luz no siguió al interruptor manual a tiempo"
        assert time.monotonic() - t0 <= MANUAL_VISIBLE_S
        assert _room1_light(seen)[0]["reason_text"] == "Manual desde la app"
        assert _room1_light(seen)[0]["light_text"] == "Encendida"

        sim.kill()
        sim.wait(timeout=5)
        t_kill = time.monotonic()
        gone = stream.until(lambda ev: ev[1]["device"]["online"] is False, OFFLINE_BOUND_S)
        assert gone is not None, "la señal no se perdió dentro de %.0f s" % OFFLINE_BOUND_S
        assert time.monotonic() - t_kill <= OFFLINE_BOUND_S
        assert gone[1]["device"]["badge_text"] == "sin señal"
    finally:
        stream.close()
        if sim is not None and sim.poll() is None:
            sim.kill()
            sim.wait(timeout=5)


def test_two_stream_clients_independent(backend_server):
    host, port = backend_server
    _, cookie = _register(host, port)
    first = Stream(host, port, cookie)
    second = Stream(host, port, cookie)
    try:
        assert first.next(10)[0] == "snapshot"
        assert second.next(10)[0] == "snapshot"
        first.close()
        deltas = 0
        deadline = time.monotonic() + 8
        while deltas < 2 and time.monotonic() < deadline:
            try:
                name, _ = second.next(max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                break
            deltas += name == "delta"
        assert deltas >= 2
    finally:
        first.close()
        second.close()
