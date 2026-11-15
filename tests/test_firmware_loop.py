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
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware"
SHARED = ROOT / "shared"
FW_MODULES = ("app", "net", "httpmini", "engine", "drivers")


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

    def hostname(name=None):
        if name is not None:
            mod.hostnames.append(name)
        return mod.hostnames[-1] if mod.hostnames else "MicroPython"

    class WLAN:
        PM_NONE = 0

        def __init__(self, iface):
            self.iface = iface
            self.up = False
            self.ssid = None

        def active(self, flag=None):
            if flag is None:
                return mod.active_state[self.iface]
            mod.active_state[self.iface] = bool(flag)

        def config(self, **kw):
            return None

        def connect(self, ssid, password=None):
            mod.tried.append(ssid)
            self.ssid = ssid

        def isconnected(self):
            return self.ssid in accept

        def status(self):
            return 201

        def disconnect(self):
            self.ssid = None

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
def fw(monkeypatch):
    """Fresh import of firmware/app.py with a fake `network` module."""
    for name in FW_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "network", make_fake_network())
    monkeypatch.syspath_prepend(str(SHARED))
    monkeypatch.syspath_prepend(str(FIRMWARE))
    importlib.invalidate_caches()
    app = importlib.import_module("app")
    yield app
    for name in FW_MODULES:
        sys.modules.pop(name, None)


def sala():
    return json.loads((SHARED / "sala_config.json").read_text())


def sensor_ids(cfg):
    """Sensor ids by driver, from the config document (no ids hardcoded)."""
    by = {}
    for s in cfg["sensors"]:
        by[s["driver"]] = s["id"]
    return by["adc"], by["digital"], by["hcsr04"]


def levels(cfg):
    """(dark LDR value, hand distance, no-hand distance, no-motion) derived from the rule."""
    auto = cfg["rooms"][0]["auto"]
    ldr, pir, hc = sensor_ids(cfg)
    dark = next(c for c in auto["require"] if c["sensor_id"] == ldr)["threshold"] - 1
    hand = next(c for c in auto["trigger"] if c["sensor_id"] == hc)["threshold"] - 1
    far = next(s for s in cfg["sensors"] if s["id"] == hc)["params"]["max_cm"]
    return dark, hand, far, 0.0


def build_fake(app, cfg, dark, hand, motion=0.0):
    ldr, pir, hc = sensor_ids(cfg)
    drivers = {ldr: FakeSensor(dark), pir: FakeSensor(motion), hc: FakeSensor(hand)}
    sensors = [app.make_sensor(s, drivers[s["id"]]) for s in cfg["sensors"]]
    pin = FakePin()
    rooms = [app.make_room(cfg["rooms"][0], pin)]
    return drivers, sensors, rooms, pin


async def run_for(seconds, *coros):
    tasks = [asyncio.ensure_future(c) for c in coros]
    await asyncio.sleep(seconds)
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


# ---------------------------------------------------------------- behavior

def test_control_loop_keeps_ticking_while_backend_blackholed(fw, capsys):
    cfg = sala()
    dark, hand, far, _ = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, hand)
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
    dark, hand, far, _ = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, hand)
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
    dark, hand, far, _ = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, hand)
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
    dark, hand, far, _ = levels(cfg)
    drivers, sensors, rooms, pin = build_fake(fw, cfg, dark, hand)
    stats = fw.new_stats()
    ldr, pir, hc = sensor_ids(cfg)

    async def scenario():
        await asyncio.sleep(0.6)
        assert pin.v == 1
        drivers[hc].value = far  # the hand leaves

    async def go():
        await run_for(2.0, fw.control_loop(rooms, sensors, stats), scenario())

    asyncio.run(go())
    assert pin.v == 0
    assert rooms[0]["reason"] == "auto:idle"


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
            assert n.id not in ("httpmini", "net"), "control_loop must not touch the network modules"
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
        hc = next(s for s in sala()["sensors"] if s["driver"] == "hcsr04")
        no_echo = copy.deepcopy(hc)
        no_echo["pin"] = 1
        no_echo["params"]["echo_pin"] = None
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
