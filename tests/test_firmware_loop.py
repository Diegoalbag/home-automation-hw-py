"""Firmware app.py (engine + httpmini + net) on the laptop with fake hardware.

No board, no hotspot and no GPIO number are needed. Every input is derived from
shared/sala_config.json at test time, so the pins written in Plan 01-04 and the
calibration of Plan 01-05 never break this suite.
"""
import ast
import asyncio
import copy
import importlib
import json
import py_compile
import sys
import time
import types
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.app import control
from backend.app.models import Rule

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
SHARED = ROOT / "shared"
FW_MODULES = ("app", "net", "httpmini", "engine", "drivers", "cfgstore")


# ---------------------------------------------------------------- fakes

def make_fake_network(accept=()):
    """A fake `network` module: WLAN joins only SSIDs in `accept`, records `tried`.

    Like a fresh MicroPython install, the access point (AP_IF) starts active; the
    module-level hostname() records the names it is given.
    """
    mod = types.ModuleType("network")
    mod.STA_IF = 0
    mod.AP_IF = 1
    mod.tried = []
    mod.hostnames = []
    mod.active_state = {0: False, 1: True}
    mod.joined = {0: None, 1: None}  # the SSID each interface joined: WLAN(STA_IF) is a singleton on a real board

    def hostname(name=None):
        if name is not None:
            mod.hostnames.append(name)
        return mod.hostnames[-1] if mod.hostnames else "MicroPython"

    class WLAN:
        PM_NONE = 0

        def __init__(self, iface):
            self.iface = iface
            self.up = False

        def active(self, flag=None):
            if flag is None:
                return mod.active_state[self.iface]
            mod.active_state[self.iface] = bool(flag)

        def config(self, **kw):
            return None

        def connect(self, ssid, password=None):
            mod.tried.append(ssid)
            mod.joined[self.iface] = ssid

        def isconnected(self):
            return mod.joined[self.iface] in accept

        def status(self):
            return 201

        def disconnect(self):
            mod.joined[self.iface] = None

        def ifconfig(self):
            return ("10.0.0.7", "255.255.255.0", "10.0.0.1", "10.0.0.1")

    mod.WLAN = WLAN
    mod.hostname = hostname
    return mod


def make_fake_machine():
    """A fake `machine` module that models the ESP8266 port faithfully (RESEARCH addendum S7).

    ADC takes exactly one positional integer, only channel 0 exists, keyword
    arguments are rejected and there are no ATTN_* constants, so an ESP32-only
    call (ADC(Pin(n), atten=...)) fails here instead of on the board.
    """
    machine = types.ModuleType("machine")

    class Pin:
        IN = 0
        OUT = 1

        def __init__(self, *a, **k):
            pass

    class ADC:
        built = []

        def __init__(self, channel):
            if not isinstance(channel, int) or isinstance(channel, bool):
                raise TypeError("can't convert %s to int" % type(channel).__name__)
            if channel != 0:
                raise ValueError("ADC(%d) does not exist" % channel)
            ADC.built.append(channel)

        def read_u16(self):
            return 40000

    machine.Pin = Pin
    machine.ADC = ADC
    machine.time_pulse_us = lambda *a: -2
    return machine


class FakeSensor:
    def __init__(self, value):
        self.value = value
        self.fails = 0

    def read(self, now_ms):
        return self.value


class FakePin:
    def __init__(self):
        self.v = None
        self.writes = []

    def value(self, v=None):
        if v is None:
            return self.v
        self.v = v
        self.writes.append(v)


@pytest.fixture
def fw(monkeypatch, tmp_path):
    """Fresh import of firmware/app.py with a fake `network` module; the saved document goes to tmp_path."""
    for name in FW_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "network", make_fake_network())
    monkeypatch.syspath_prepend(str(SHARED))
    monkeypatch.syspath_prepend(str(FIRMWARE))
    importlib.invalidate_caches()
    app = importlib.import_module("app")
    app.CFG_PATH = str(tmp_path / "sala_config.json")  # no test ever writes into the repo
    yield app
    for name in FW_MODULES:
        sys.modules.pop(name, None)


def sala():
    return json.loads((SHARED / "sala_config.json").read_text())


def sensor_ids(cfg):
    """(adc id, PIR id) by role, from the config document (no ids hardcoded): digital = PIR (DEC-12)."""
    ldr = pir = None
    for s in cfg["sensors"]:
        if s["driver"] == "adc":
            ldr = s["id"]
        elif s["driver"] == "digital":
            pir = s["id"]
    return ldr, pir


def levels(cfg):
    """(dark LDR value, motion detected, no motion) derived from the rule."""
    auto = cfg["rooms"][0]["auto"]
    ldr, pir = sensor_ids(cfg)
    dark = next(c for c in auto["trigger"] if c["sensor_id"] == ldr)["threshold"] - 1
    on = float(next(c for c in auto["trigger"] if c["sensor_id"] == pir)["threshold"])
    off = 0.0
    return dark, on, off


def build_fake(app, cfg, dark, motion):
    ldr, pir = sensor_ids(cfg)
    drivers = {ldr: FakeSensor(dark), pir: FakeSensor(motion)}
    sensors = [app.make_sensor(s, drivers[s["id"]]) for s in cfg["sensors"]]
    pin = FakePin()
    rooms = [app.make_room(cfg["rooms"][0], pin)]
    return drivers, sensors, rooms, pin


async def run_scenario(scenario, *coros):
    """Run `coros` in the background until the `scenario` coroutine finishes, then stop them."""
    tasks = [asyncio.ensure_future(c) for c in coros]
    try:
        await scenario
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def device_cfg(backend_server, **extra):
    dev = json.loads((FIRMWARE / "device_config.example.json").read_text())
    dev["backend_host"], dev["backend_port"] = backend_server
    dev["device_token"] = "test-token"
    dev.pop("networks")
    dev.update(extra)
    return dev


async def run_for(seconds, *coros):
    tasks = [asyncio.ensure_future(c) for c in coros]
    await asyncio.sleep(seconds)
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


# ---------------------------------------------------------------- behavior

def test_control_loop_keeps_ticking_while_backend_blackholed(fw, capsys):
    cfg = sala()
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    dev = {
        "device_id": "casa-sala",
        "device_token": "x",
        "backend_host": "10.255.255.1",
        "backend_port": 8000,
        "timeout_s": 1,
    }

    async def go():
        await run_for(
            2.5,
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )

    asyncio.run(go())
    out = capsys.readouterr().out
    assert stats["ticks"] >= 15
    assert stats["gap_max"] < 300
    assert pin.v == 1
    assert rooms[0]["reason"] == "auto:trigger"
    assert stats["net_ok"] == 0
    assert stats["net_fail"] >= 1
    assert any(line.startswith("light 1 1 auto:trigger {") for line in out.splitlines())


def test_net_task_reports_to_real_backend(fw, backend_server, monkeypatch, capsys):
    import gc

    monkeypatch.setattr(gc, "mem_free", lambda: 20000, raising=False)
    cfg = sala()
    cfg["sync_ms"] = 200
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    dev = json.loads((FIRMWARE / "device_config.example.json").read_text())
    dev["backend_host"], dev["backend_port"] = backend_server
    dev["device_token"] = "test-token"
    dev.pop("networks")

    async def go():
        await run_for(
            2.5,
            fw.control_loop(rooms, sensors, stats, status_every_ms=500),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )

    asyncio.run(go())
    assert stats["net_ok"] >= 1
    assert stats["gap_win"] < 300
    assert stats["mem_gc_min"] == 20000
    ctl = [l for l in capsys.readouterr().out.splitlines() if l.startswith("ctl ")]
    assert ctl
    assert "memgc=20000" in ctl[-1]
    head, _, tail = ctl[-1].partition(" vals=")
    assert head.endswith(" v=0") and tail
    vals = ast.literal_eval(tail)
    assert isinstance(vals, dict) and sensor_ids(cfg)[0] in vals


def test_memgc_is_minus_one_before_any_sync(fw, capsys):
    cfg = sala()
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    assert stats["mem_gc_min"] == -1

    async def go():
        await run_for(0.8, fw.control_loop(rooms, sensors, stats, status_every_ms=300))

    asyncio.run(go())
    ctl = [l for l in capsys.readouterr().out.splitlines() if l.startswith("ctl ")]
    assert ctl and all("memgc=-1" in l for l in ctl)


def test_connect_known_uses_second_network(fw, monkeypatch):
    fake = make_fake_network(accept={"backup"})
    monkeypatch.setitem(sys.modules, "network", fake)
    import net  # imported by app already against the first fake; reload against this one

    net = importlib.reload(net)
    networks = [
        {"ssid": "phone", "password": "x"},
        {"ssid": "backup", "password": "y"},
    ]
    wlan = asyncio.run(net.connect_known(networks, per_net_s=1))
    assert wlan.isconnected()
    assert fake.tried == ["phone", "backup"]


def test_connect_known_turns_ap_off_and_sets_hostname(fw, monkeypatch, capsys):
    fake = make_fake_network(accept={"phone"})
    monkeypatch.setitem(sys.modules, "network", fake)
    import net

    net = importlib.reload(net)
    assert fake.active_state[fake.AP_IF] is True  # fresh-install behavior
    networks = [{"ssid": "phone", "password": "x"}]
    wlan = asyncio.run(net.connect_known(networks, per_net_s=1, hostname="casa-sala"))
    assert wlan.isconnected()
    assert fake.active_state[fake.AP_IF] is False
    assert fake.hostnames == ["casa-sala"]
    assert "net ok phone 10.0.0.7 ap False" in capsys.readouterr().out.splitlines()


def test_hold_then_off_on_fake_hardware(fw):
    cfg = sala()
    cfg["rooms"][0]["auto"]["hold_s"] = 0.3
    cfg["rooms"][0]["auto"]["min_on_s"] = 0
    dark, on, off = levels(cfg)
    # Bright room: movement alone drives the light (night OR movement, DEC-14).
    drivers, sensors, rooms, pin = build_fake(fw, cfg, bright_value(cfg), on)
    stats = fw.new_stats()
    ldr, pir = sensor_ids(cfg)

    async def scenario():
        await asyncio.sleep(0.6)
        assert pin.v == 1
        drivers[pir].value = off  # the motion stops

    async def go():
        await run_for(2.0, fw.control_loop(rooms, sensors, stats), scenario())

    asyncio.run(go())
    assert pin.v == 0
    assert rooms[0]["reason"] == "auto:idle"


def test_dark_alone_holds_then_off_when_uncovered_on_fake_hardware(fw):
    cfg = sala()
    cfg["rooms"][0]["auto"]["hold_s"] = 0.3
    cfg["rooms"][0]["auto"]["min_on_s"] = 0
    for sensor in cfg["sensors"]:
        sensor["params"]["smooth"] = 1  # no averaging: the uncovered reading must show at once
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, off)  # night, nobody moving
    stats = fw.new_stats()
    ldr, pir = sensor_ids(cfg)
    seen = {}

    async def scenario():
        await asyncio.sleep(0.6)
        seen["dark_pin"], seen["dark_reason"] = pin.v, rooms[0]["reason"]
        drivers[ldr].value = bright_value(cfg)  # the LDR is uncovered

    async def go():
        await run_for(2.0, fw.control_loop(rooms, sensors, stats), scenario())

    asyncio.run(go())
    assert seen["dark_pin"] == 1 and seen["dark_reason"] == "auto:trigger"
    assert pin.v == 0
    assert rooms[0]["reason"] == "auto:idle"



# ---------------------------------------------------------------- server config reaches the board (Plan 02-03)

def bright_value(cfg):
    """An LDR reading above the release value of the LDR rule, so Auto keeps the light off."""
    rule = cfg["rooms"][0]["auto"]["trigger"][0]
    return rule["threshold"] + rule.get("hyst", 0) + 1


def test_manual_switch_in_app_drives_firmware_pin(fw, backend_server, db_session):
    cfg = sala()
    original = copy.deepcopy(cfg)
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, bright_value(cfg), off)
    stats = fw.new_stats()
    dev = device_cfg(backend_server)
    seen = {}

    def change():
        control.set_room_mode(db_session, 1, "manual")
        control.set_manual_on(db_session, 1, True)

    async def scenario():
        await asyncio.sleep(1.5)
        assert pin.v == 0
        t0 = time.monotonic()
        await asyncio.to_thread(change)
        while time.monotonic() - t0 < 2.5 and pin.v != 1:
            await asyncio.sleep(0.05)
        seen["dt"] = time.monotonic() - t0
        seen["pin"] = pin.v
        seen["reason"] = rooms[0]["reason"]

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )
    )
    assert seen["pin"] == 1, "the light did not follow the Manual switch within 2.5 s"
    assert seen["reason"] == "manual"
    saved = json.loads(Path(fw.CFG_PATH).read_text())
    assert saved["version"] == control.get_config_version(db_session)
    assert saved["rooms"][0]["mode"] == "manual" and saved["rooms"][0]["manual_on"] is True
    assert saved["sensors"] == original["sensors"]
    assert [r["light"] for r in saved["rooms"]] == [r["light"] for r in original["rooms"]]
    assert 1 <= stats["cfg_saves"] <= 2
    assert not Path(fw.CFG_PATH + ".tmp").exists()


def test_threshold_edit_applies_without_reboot(fw, backend_server, db_session):
    cfg = sala()
    dark, on, off = levels(cfg)
    reading = bright_value(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, reading, off)  # bright, nobody moving
    stats = fw.new_stats()
    dev = device_cfg(backend_server)
    ldr = sensor_ids(cfg)[0]
    seen = {}

    def edit():
        rule = db_session.scalar(select(Rule).where(Rule.room_id == 1, Rule.sensor_id == ldr))
        rule.threshold = reading + 1000
        control.bump_config_version(db_session)
        db_session.commit()

    async def scenario():
        await asyncio.sleep(1.5)
        seen["before"] = pin.v
        t0 = time.monotonic()
        await asyncio.to_thread(edit)
        while time.monotonic() - t0 < 2.5 and pin.v != 1:
            await asyncio.sleep(0.05)
        seen["pin"] = pin.v
        seen["reason"] = rooms[0]["reason"]

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )
    )
    assert seen["before"] == 0
    assert seen["pin"] == 1, "the new threshold was not applied within 2.5 s"
    assert seen["reason"] == "auto:trigger"


def test_cfgstore_merge_keeps_hardware(fw):
    cs = fw.cfgstore
    cur = sala()
    for i, s in enumerate(cur["sensors"]):
        s["pin"] = 10 + i
    cur["rooms"][0]["light"]["pin"] = 20
    hardware = copy.deepcopy((cur["sensors"], cur["rooms"][0]["light"]))
    room_ref = cur["rooms"][0]

    new = copy.deepcopy(cur)
    new["version"] = 5
    new["sync_ms"] = 2000
    for s in new["sensors"]:
        s["pin"] = 99
        s["driver"] = "other"
    new["sensors"].append({"id": 77, "driver": "adc", "pin": 1})
    new["rooms"][0]["light"] = {"pin": 98, "active_high": False}
    new["rooms"][0]["mode"] = "manual"
    new["rooms"][0]["manual_on"] = True
    new["rooms"].append({"id": 99, "mode": "auto", "light": {"pin": 3}})
    assert cs.merge(cur, new) is True
    assert (cur["sensors"], cur["rooms"][0]["light"]) == hardware
    assert cur["rooms"][0] is room_ref  # the control loop holds this dict
    assert cur["rooms"][0]["mode"] == "manual" and cur["rooms"][0]["manual_on"] is True
    assert len(cur["rooms"]) == 1
    assert cur["version"] == 5 and cur["sync_ms"] == 2000

    # Invalid documents change nothing.
    before = copy.deepcopy(cur)
    bad_version = copy.deepcopy(new)
    del bad_version["version"]
    bad_mode = copy.deepcopy(new)
    bad_mode["version"] = 6
    bad_mode["rooms"][0]["mode"] = "x"
    bad_op = copy.deepcopy(new)
    bad_op["version"] = 7
    bad_op["rooms"][0]["auto"]["trigger"][0]["op"] = "!="
    for bad in (bad_version, bad_mode, bad_op, "texto", None, {"version": 8, "rooms": "no"}):
        assert cs.merge(cur, bad) is False
        assert cur == before

    # sync_ms is clamped to 500..60000.
    for given, want in ((100, 500), (999999, 60000), (1500, 1500)):
        doc = copy.deepcopy(new)
        doc["version"] = 10
        doc["sync_ms"] = given
        assert cs.merge(cur, doc) is True
        assert cur["sync_ms"] == want

    # A room that arrives without rules loses its `auto` and follows default_on.
    doc = copy.deepcopy(new)
    doc["version"] = 11
    doc["rooms"][0]["mode"] = "auto"
    del doc["rooms"][0]["auto"]
    assert "auto" in cur["rooms"][0]
    assert cs.merge(cur, doc) is True
    assert "auto" not in cur["rooms"][0]


def test_cfgstore_save_and_load_fallback(fw, tmp_path, monkeypatch):
    cs = fw.cfgstore
    doc = sala()
    path = str(tmp_path / "doc.json")
    cs.save(doc, path)
    assert cs.load(path) == doc
    assert not Path(path + ".tmp").exists()

    only_tmp = str(tmp_path / "solo-tmp.json")
    Path(only_tmp + ".tmp").write_text(json.dumps(doc))
    assert cs.load(only_tmp) == doc

    broken = str(tmp_path / "roto.json")
    Path(broken).write_text("{no es json")
    Path(broken + ".tmp").write_text(json.dumps(doc))
    assert cs.load(broken) == doc

    no_lists = str(tmp_path / "vacio.json")
    Path(no_lists).write_text(json.dumps({"version": 1}))
    assert cs.load(no_lists) is None
    assert cs.load(str(tmp_path / "no-existe.json")) is None

    # FAT refuses to rename over an existing file: save must still leave one valid main file.
    real_rename = cs.os.rename

    def fat_rename(src, dst):
        if Path(dst).exists():
            raise OSError(17, "File exists")
        real_rename(src, dst)

    monkeypatch.setattr(cs.os, "rename", fat_rename)
    newer = copy.deepcopy(doc)
    newer["version"] = 42
    cs.save(newer, path)
    assert json.loads(Path(path).read_text())["version"] == 42
    assert not Path(path + ".tmp").exists()


def test_config_saved_only_on_version_change(fw, capsys):
    cfg = sala()
    stats = fw.new_stats()

    def response(version, mode="manual"):
        doc = sala()
        doc["version"] = version
        doc["rooms"][0]["mode"] = mode
        return {"config_version": version, "config": doc}

    fw.apply_response(cfg, response(2), stats)
    assert stats["cfg_saves"] == 1 and cfg["version"] == 2
    fw.apply_response(cfg, response(2), stats)
    assert stats["cfg_saves"] == 1
    fw.apply_response(cfg, response(3), stats)
    assert stats["cfg_saves"] == 2 and cfg["version"] == 3
    fw.apply_response(cfg, {"ok": True}, stats)  # no config in the answer
    fw.apply_response(cfg, None, stats)
    assert stats["cfg_saves"] == 2

    fw.apply_response(cfg, response(9, mode="x"), stats)  # invalid: rejected, current one keeps running
    assert stats["cfg_saves"] == 2 and cfg["version"] == 3
    lines = capsys.readouterr().out.splitlines()
    assert "cfg v=2" in lines and "cfg v=3" in lines and "cfg rechazada" in lines



# ---------------------------------------------------------------- offline and reconnect (Plan 02-03 Task 2)

def test_boot_from_saved_document_applies_light_without_backend(fw, capsys):
    cfg = sala()
    cfg["rooms"][0]["mode"] = "manual"
    cfg["rooms"][0]["manual_on"] = True
    cfg["version"] = 7
    fw.cfgstore.save(cfg, fw.CFG_PATH)
    saved = fw.cfgstore.load(fw.CFG_PATH)  # what run() does before build() and before any network call
    assert saved is not None
    dark, on, off = levels(saved)
    drivers, sensors, rooms, pin = build_fake(fw, saved, bright_value(saved), off)
    stats = fw.new_stats()
    dev = {
        "device_id": "casa-sala",
        "device_token": "x",
        "backend_host": "10.255.255.1",
        "backend_port": 8000,
        "timeout_s": 1,
    }
    seen = {}

    async def scenario():
        await asyncio.sleep(1.0)
        seen["pin"] = pin.v
        seen["reason"] = rooms[0]["reason"]
        await asyncio.sleep(2.0)

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(saved, dev, rooms, sensors, stats),
        )
    )
    assert seen["pin"] == 1 and seen["reason"] == "manual"
    assert stats["net_ok"] == 0
    assert stats["gap_max"] < 300


def test_wifi_drop_rejoins_through_known_networks(fw, backend_server, monkeypatch, capsys):
    accept = {"phone"}
    fake = make_fake_network(accept=accept)
    monkeypatch.setitem(sys.modules, "network", fake)
    importlib.reload(fw.net)
    cfg = sala()
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    dev = device_cfg(
        backend_server,
        networks=[{"ssid": "phone", "password": "p1"}, {"ssid": "backup", "password": "p2"}],
        join_s=1,
    )
    seen = {}

    async def scenario():
        await asyncio.sleep(1.5)
        seen["ok_before"] = stats["net_ok"]
        accept.discard("phone")  # the hotspot goes away, the backup network is still there
        accept.add("backup")
        await asyncio.sleep(5.0)

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )
    )
    out = capsys.readouterr().out.splitlines()
    assert "net perdida" in out
    assert stats.get("wifi_drops", 0) >= 1
    assert fake.tried[-2:] == ["phone", "backup"]
    assert seen["ok_before"] >= 1
    assert stats["net_ok"] > seen["ok_before"], "syncs did not resume after the rejoin"
    assert stats["gap_max"] < 300


def test_backend_returns_without_restart(fw, backend_server, monkeypatch):
    cfg = sala()
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    dev = device_cfg(backend_server)
    real = fw.httpmini.request
    t0 = time.monotonic()

    def refusing(t):
        return t < 1.5 or 3.0 <= t < 4.5  # refused at boot, then again in the middle of the run

    async def request(*a, **k):
        if refusing(time.monotonic() - t0):
            raise OSError(111, "connection refused")
        return await real(*a, **k)

    monkeypatch.setattr(fw.httpmini, "request", request)
    seen = {}

    async def scenario():
        await asyncio.sleep(4.6)
        seen["ok_at_4_6"] = stats["net_ok"]
        await asyncio.sleep(2.5)

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )
    )
    assert stats["net_fail"] >= 1
    assert seen["ok_at_4_6"] >= 1
    assert stats["net_ok"] > seen["ok_at_4_6"], "syncs did not resume after the backend came back"
    assert stats["gap_max"] < 300


def test_no_token_or_wifi_password_in_output(fw, backend_server, monkeypatch, capsys):
    accept = {"phone"}
    fake = make_fake_network(accept=accept)
    monkeypatch.setitem(sys.modules, "network", fake)
    importlib.reload(fw.net)
    cfg = sala()
    dark, on, off = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, on)
    stats = fw.new_stats()
    dev = device_cfg(
        backend_server,
        device_token="secreto-token-x",  # wrong on purpose: the backend answers 401 and the board prints the status
        networks=[{"ssid": "phone", "password": "clave-wifi-x"}, {"ssid": "backup", "password": "clave-wifi-x"}],
        join_s=1,
    )

    async def scenario():
        await asyncio.sleep(1.0)
        accept.discard("phone")
        accept.add("backup")
        await asyncio.sleep(3.5)
        good = sala()
        good["version"] = 12
        fw.apply_response(cfg, {"config": good}, stats)  # cfg v=12
        bad = sala()
        bad["version"] = 13
        bad["rooms"][0]["mode"] = "x"
        fw.apply_response(cfg, {"config": bad}, stats)  # cfg rechazada

    asyncio.run(
        run_scenario(
            scenario(),
            fw.control_loop(rooms, sensors, stats, status_every_ms=500),
            fw.net_task(cfg, dev, rooms, sensors, stats),
        )
    )
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "net perdida" in text and "cfg v=12" in text and "cfg rechazada" in text
    assert "sync status 401" in text
    assert "secreto-token-x" not in text
    assert "clave-wifi-x" not in text


def test_run_loads_document_before_build_and_main_starts_control_loop_first():
    tree = _parse(FIRMWARE / "app.py")
    run_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run")
    main_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "main")

    def first_line(fn, name):
        lines = []
        for n in ast.walk(fn):
            if isinstance(n, ast.Call):
                f = n.func
                called = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                if called == name:
                    lines.append(n.lineno)
        assert lines, "%s does not call %s" % (fn.name, name)
        return min(lines)

    assert first_line(run_fn, "load") < first_line(run_fn, "build") < first_line(run_fn, "run")
    assert first_line(main_fn, "control_loop") < first_line(main_fn, "net_task")
    assert not any(isinstance(n, ast.Name) and n.id == "net" for n in ast.walk(run_fn)), "run() must not touch the network"


# ---------------------------------------------------------------- structure

def _parse(path):
    return ast.parse(Path(path).read_text(), filename=str(path))


def test_control_loop_never_awaits_network():
    tree = _parse(FIRMWARE / "app.py")
    fn = next(
        n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "control_loop"
    )
    awaits = [n for n in ast.walk(fn) if isinstance(n, ast.Await)]
    assert awaits, "control_loop must await its sleep"
    for a in awaits:
        assert isinstance(a.value, ast.Call), "control_loop may only await a call"
        f = a.value.func
        assert isinstance(f, ast.Name) and f.id == "sleep_ms", "control_loop awaits only sleep_ms"
    for n in ast.walk(fn):
        if isinstance(n, ast.Name):
            assert n.id not in ("httpmini", "net", "cfgstore"), "control_loop must not touch the network or flash modules"
        if isinstance(n, ast.Attribute):
            assert n.attr not in ("request", "connect_known"), "control_loop must not call the network"


def test_no_scan_call_and_no_gpio_literals(monkeypatch):
    for path in sorted(FIRMWARE.glob("*.py")):
        for n in ast.walk(_parse(path)):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Attribute):
                assert f.attr != "scan", "%s calls scan() (blocks the interpreter)" % path.name
                name = f.attr
            elif isinstance(f, ast.Name):
                name = f.id
            else:
                continue
            if name in ("Pin", "ADC") and n.args:
                first = n.args[0]
                assert not (
                    isinstance(first, ast.Constant) and isinstance(first.value, int)
                ), "%s has a GPIO number literal (D-07)" % path.name

    # D-07: a null pin raises a clear Spanish error instead of guessing one.
    machine = make_fake_machine()
    for name in FW_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "network", make_fake_network())
    monkeypatch.syspath_prepend(str(SHARED))
    monkeypatch.syspath_prepend(str(FIRMWARE))
    importlib.invalidate_caches()
    try:
        drivers = importlib.import_module("drivers")
        app = importlib.import_module("app")
        assert set(drivers.REGISTRY) == {"adc", "digital", "hcsr04"}
        for scfg in sala()["sensors"]:
            nulled = copy.deepcopy(scfg)
            nulled["pin"] = None
            with pytest.raises(ValueError, match="pin sin asignar"):
                drivers.make(nulled)
        no_echo = {
            "id": 9, "pin": 1, "driver": "hcsr04",
            "params": {"echo_pin": None, "timeout_us": 12000, "max_cm": 200},
        }
        with pytest.raises(ValueError, match="pin sin asignar"):
            drivers.make(no_echo)
        room_cfg = {"sensors": [], "rooms": [{"id": 1, "light": {"pin": None, "active_high": True}}]}
        with pytest.raises(ValueError, match="pin de luz sin asignar"):
            app.build(room_cfg)
    finally:
        for name in FW_MODULES:
            sys.modules.pop(name, None)


def test_adc_driver_uses_channel_0_only(monkeypatch):
    machine = make_fake_machine()
    assert not [a for a in dir(machine.ADC) if a.startswith("ATTN_")]
    for name in FW_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "network", make_fake_network())
    monkeypatch.syspath_prepend(str(SHARED))
    monkeypatch.syspath_prepend(str(FIRMWARE))
    importlib.invalidate_caches()
    try:
        drivers = importlib.import_module("drivers")  # imports without any ATTN_* constant
        scfg = copy.deepcopy(next(s for s in sala()["sensors"] if s["driver"] == "adc"))
        scfg["pin"] = 0  # the channel comes from the config document
        drv = drivers.make(scfg)
        assert machine.ADC.built == [0]
        assert drv.read(0) == 40000
        scfg["pin"] = 34  # an ESP32 pin number is not a channel on the ESP8266
        with pytest.raises(ValueError, match="canal ADC 0"):
            drivers.make(scfg)
        assert machine.ADC.built == [0]
    finally:
        for name in FW_MODULES:
            sys.modules.pop(name, None)


def test_firmware_sources_compile(tmp_path):
    files = sorted(FIRMWARE.glob("*.py"))
    assert files
    for i, path in enumerate(files):
        py_compile.compile(str(path), cfile=str(tmp_path / ("%d.pyc" % i)), doraise=True)


def test_digital_driver_invert(monkeypatch):
    machine = make_fake_machine()
    for name in FW_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "network", make_fake_network())
    monkeypatch.syspath_prepend(str(SHARED))
    monkeypatch.syspath_prepend(str(FIRMWARE))
    importlib.invalidate_caches()

    class StubPin:
        def __init__(self, v):
            self.v = v

        def value(self):
            return self.v

    try:
        drivers = importlib.import_module("drivers")
        inv = drivers.Digital(14, invert=True)
        inv.p = StubPin(0)
        assert inv.read(0) == 1.0
        inv.p = StubPin(1)
        assert inv.read(0) == 0.0
        plain = drivers.Digital(13)
        plain.p = StubPin(1)
        assert plain.read(0) == 1.0
        plain.p = StubPin(0)
        assert plain.read(0) == 0.0
        warm = drivers.Digital(14, warmup_s=60, invert=True)
        warm.p = StubPin(0)
        assert warm.read(59999) == 0.0
        assert warm.read(60000) == 1.0
        scfg = {"id": 9, "room_id": 1, "driver": "digital", "pin": 12, "params": {"invert": True}}
        drv = drivers.make(scfg)
        assert isinstance(drv, drivers.Digital)
        drv.p = StubPin(0)
        assert drv.read(0) == 1.0
        drv.p = StubPin(1)
        assert drv.read(0) == 0.0
    finally:
        for name in FW_MODULES:
            sys.modules.pop(name, None)
