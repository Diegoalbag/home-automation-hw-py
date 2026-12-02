# ESP8266 application: a control loop that NEVER touches the network, plus a network
# task that reports to the backend. MicroPython 1.29 and CPython 3.14 (laptop harness).
# No f-strings and no annotations on purpose. `machine` and `drivers` are imported
# only inside build() so the laptop harness needs no fake hardware modules.
import asyncio
import gc
import time

try:
    import json
except ImportError:
    import ujson as json

import cfgstore
import engine
import httpmini
import net

CFG_PATH = "sala_config.json"

_MP = hasattr(time, "ticks_ms")
_clk = [0, 0]  # MicroPython: last ticks_ms, accumulated ms (non-wrapping)


def now_ms():
    if _MP:
        t = time.ticks_ms()
        _clk[1] += time.ticks_diff(t, _clk[0])
        _clk[0] = t
        return _clk[1]
    return int(time.monotonic() * 1000)


async def sleep_ms(ms):
    if hasattr(asyncio, "sleep_ms"):
        await asyncio.sleep_ms(ms)
    else:
        await asyncio.sleep(ms / 1000)


def new_stats():
    return {
        "ticks": 0,
        "gap_max": 0,
        "gap_win": 0,
        "net_ok": 0,
        "net_fail": 0,
        "hc_fails": 0,
        "cfg_saves": 0,
        "wifi_drops": 0,
        "mem_gc_min": -1,  # lowest free heap measured right after a gc.collect() (Plan 01-05 gate)
        "boot_ms": now_ms(),
    }


def _mem_free():
    f = getattr(gc, "mem_free", None)
    if f is None:
        return -1
    return f()


def _note_heap(stats):
    """Collect, then keep the lowest free heap seen right after a collection."""
    gc.collect()
    free = _mem_free()
    if free >= 0 and (stats["mem_gc_min"] < 0 or free < stats["mem_gc_min"]):
        stats["mem_gc_min"] = free


def make_sensor(scfg, drv):
    p = scfg.get("params", {})
    return {
        "id": scfg["id"],
        "drv": drv,
        "flt": engine.Filter(p.get("smooth", 1), p.get("median", False)),
        "poll_ms": scfg.get("poll_ms", 200),
        "next_ms": 0,
        "value": None,
        "at_ms": 0,
    }


def make_room(rcfg, pin):
    light = rcfg.get("light", {})
    room = {
        "cfg": rcfg,
        "pin": pin,
        "active_high": light.get("active_high", True),
        "st": engine.new_state(),
        "on": False,
        "reason": "default",
    }
    pin.value(1 if room["active_high"] is False else 0)  # start OFF
    return room


def _write_light(room, on):
    room["pin"].value(1 if on == room["active_high"] else 0)


async def control_loop(rooms, sensors, stats, period_ms=100, status_every_ms=5000, version=0):
    last = now_ms()
    next_status = last + status_every_ms
    while True:
        now = now_ms()
        gap = now - last
        last = now
        if gap > stats["gap_max"]:
            stats["gap_max"] = gap
        if gap > stats["gap_win"]:
            stats["gap_win"] = gap
        stats["ticks"] += 1

        values = {}
        hc = 0
        for s in sensors:
            if now >= s["next_ms"]:
                s["next_ms"] = now + s["poll_ms"]
                try:
                    s["value"] = s["flt"].push(s["drv"].read(now))
                    s["at_ms"] = now
                except Exception as e:
                    print("sensor fail", s["id"], repr(e))
            if s["value"] is not None:
                values[s["id"]] = s["value"]
            hc += getattr(s["drv"], "fails", 0)
        stats["hc_fails"] = hc

        for r in rooms:
            on, reason = engine.evaluate(r["cfg"], values, r["st"], now)
            _write_light(r, on)
            if on != r["on"]:
                print("light %d %d %s %s" % (r["cfg"]["id"], 1 if on else 0, reason, values))
            r["on"] = on
            r["reason"] = reason

        if now >= next_status:
            next_status = now + status_every_ms
            print(
                "ctl ticks=%d gap=%d gap_max=%d net_ok=%d net_fail=%d hc_fails=%d mem=%d memgc=%d v=%s vals=%s"
                % (
                    stats["ticks"],
                    gap,
                    stats["gap_max"],
                    stats["net_ok"],
                    stats["net_fail"],
                    stats["hc_fails"],
                    _mem_free(),
                    stats["mem_gc_min"],
                    version,
                    values,
                )
            )
        await sleep_ms(period_ms)


def report(dev, cfg, rooms, sensors, stats):
    now = now_ms()
    readings = []
    for s in sensors:
        if s["value"] is not None:
            readings.append({"sensor_id": s["id"], "value": s["value"], "age_ms": now - s["at_ms"]})
    lights = []
    for r in rooms:
        lights.append({"room_id": r["cfg"]["id"], "on": r["on"], "reason": r["reason"]})
    events = []
    if stats["net_ok"] == 0:  # boot event rides along until the first accepted sync
        events.append({"type": "boot", "age_ms": 0})
    return {
        "device_id": dev["device_id"],
        "config_version": cfg.get("version", 0),
        "uptime_ms": now - stats["boot_ms"],
        "heap_free": _mem_free(),
        "readings": readings,
        "lights": lights,
        "events": events,
        "diag": {
            "ticks": stats["ticks"],
            "max_gap_ms": stats["gap_win"],
            "net_ok": stats["net_ok"],
            "net_fail": stats["net_fail"],
            "hc_fails": stats["hc_fails"],
            "mem_free": _mem_free(),
        },
    }


def apply_response(cfg, obj, stats):
    """Merge a `config` of a different version into the running document and keep it in flash."""
    if not isinstance(obj, dict):
        return
    new = obj.get("config")
    if not isinstance(new, dict) or new.get("version") == cfg.get("version"):
        return
    if not cfgstore.merge(cfg, new):
        print("cfg rechazada")
        return
    try:
        cfgstore.save(cfg, CFG_PATH)
        stats["cfg_saves"] += 1
    except Exception as e:
        print("cfg sin guardar", repr(e))
    print("cfg v=%s" % cfg.get("version"))


async def _join(dev):
    await net.connect_known(dev["networks"], per_net_s=dev.get("join_s", 15), hostname=dev.get("device_id"))


async def _rejoin_if_dropped(dev, stats):
    """When the Wi-Fi link is gone, say so and walk the known-network list again."""
    if dev.get("networks") and not net.is_up():
        stats["wifi_drops"] += 1
        print("net perdida")
        await _join(dev)


async def _net_body(cfg, dev, rooms, sensors, stats):
    host = dev["backend_host"]
    port = dev["backend_port"]
    tmo = dev.get("timeout_s", 3)
    if dev.get("networks"):
        await _join(dev)
    # Boot phase: GET /ping until the backend answers (cold-boot evidence in its log).
    while True:
        try:
            await _rejoin_if_dropped(dev, stats)
            st, _ = await httpmini.request(
                host,
                port,
                "GET",
                "/ping?dev=%s&up=%d" % (dev["device_id"], now_ms() - stats["boot_ms"]),
                timeout_s=tmo,
            )
            if st == 200:
                print("ping ok")
                break
            print("ping status", st)
        except Exception as e:
            stats["net_fail"] += 1
            print("net fail ping", repr(e))
            gc.collect()
        await sleep_ms(2000)
    # Steady state: POST /api/device/sync every sync_ms.
    headers = {"X-Device-Token": dev["device_token"]}
    while True:
        try:
            await _rejoin_if_dropped(dev, stats)
            st, obj = await httpmini.request(
                host,
                port,
                "POST",
                "/api/device/sync",
                obj=report(dev, cfg, rooms, sensors, stats),
                headers=headers,
                timeout_s=tmo,
            )
            if st == 200:
                stats["net_ok"] += 1
                stats["gap_win"] = 0
                apply_response(cfg, obj, stats)
            else:
                print("sync status", st)
        except Exception as e:
            stats["net_fail"] += 1
            print("net fail sync", repr(e))
        obj = None
        _note_heap(stats)
        await sleep_ms(cfg.get("sync_ms", 1000))


async def net_task(cfg, dev, rooms, sensors, stats):
    # A network bug must never end the control loop: retry the whole body forever.
    while True:
        try:
            await _net_body(cfg, dev, rooms, sensors, stats)
        except Exception as e:
            stats["net_fail"] += 1
            print("net fail task", repr(e))
            gc.collect()
            await sleep_ms(2000)


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except OSError:
        return None


def build(cfg):
    import machine
    import drivers

    sensors = []
    for scfg in cfg["sensors"]:
        sensors.append(make_sensor(scfg, drivers.make(scfg)))
    rooms = []
    for rcfg in cfg["rooms"]:
        pin_no = rcfg.get("light", {}).get("pin")
        if pin_no is None:
            raise ValueError("pin de luz sin asignar en la habitación %d: ejecuta chip-id (Plan 01-05, D-07)" % rcfg["id"])
        rooms.append(make_room(rcfg, machine.Pin(pin_no, machine.Pin.OUT)))
    return rooms, sensors


async def main(cfg, dev, rooms, sensors):
    stats = new_stats()
    tasks = [control_loop(rooms, sensors, stats, version=cfg.get("version", 0))]
    if dev is not None:
        tasks.append(net_task(cfg, dev, rooms, sensors, stats))
    await asyncio.gather(*tasks)


def run():
    try:
        import machine

        machine.freq(160000000)  # 160 MHz when the port allows it (RESEARCH addendum section 8)
    except Exception:
        pass
    cfg = cfgstore.load(CFG_PATH)
    if cfg is None:
        raise OSError("falta sala_config.json")
    dev = load_json("device_config.json")
    if dev is None:
        print("sin device_config.json: solo control local")
    rooms, sensors = build(cfg)
    asyncio.run(main(cfg, dev, rooms, sensors))
