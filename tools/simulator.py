"""Simulated ESP8266 for the Casa Domótica backend (DEV-05).

Stands in for the board when no hardware is attached: it syncs as `casa-sala` over
POST /api/device/sync through firmware/httpmini.py, evaluates every room with
shared/engine.py and prints `sim light <room> <0|1> <reason>` on each light change.
Every report carries "sim": true so the dashboard labels it "simulador".

    uv run python tools/simulator.py --host 127.0.0.1 --port 8000

The device token comes only from DEVICE_TOKEN in the environment (or the git-ignored
env file loaded by python-dotenv); it is never a flag and never printed (D-13).
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from firmware import httpmini  # noqa: E402
from shared import engine  # noqa: E402

load_dotenv(ROOT / ".env")

CONFIG_PATH = ROOT / "shared" / "sala_config.json"
CONTROL_MS = 100


def _first_threshold(cfg, sensor_id, role=None):
    """Threshold of the first condition on this sensor; role None looks in require and trigger."""
    roles = ("require", "trigger") if role is None else (role,)
    for room in cfg["rooms"]:
        for r in roles:
            for c in (room.get("auto") or {}).get(r, []):
                if c["sensor_id"] == sensor_id:
                    return c["threshold"]
    return None


def sim_values(cfg, t_s, period_s):
    """Deterministic readings derived from the config, so calibration never breaks them.

    adc: triangle wave between 0.5x and 1.5x the threshold of its first condition (require or trigger).
    digital: the k-th digital sensor by id (k = 0, 1, ...) is 1.0 during quarter (k mod 4) of each
      period, else 0.0 (the PIR, the only digital sensor in the current config, takes quarter 0).
    hcsr04: the trigger threshold minus 2 during the second quarter, else params.max_cm.
    """
    phase = (t_s / period_s) % 1.0
    values = {}
    digital_ids = sorted(s["id"] for s in cfg["sensors"] if s["driver"] == "digital")
    for s in cfg["sensors"]:
        driver = s["driver"]
        if driver == "adc":
            thr = _first_threshold(cfg, s["id"])
            thr = 1000 if thr is None else thr
            tri = 1.0 - abs(2.0 * phase - 1.0)
            values[s["id"]] = thr * (0.5 + tri)
        elif driver == "digital":
            quarter = digital_ids.index(s["id"]) % 4
            values[s["id"]] = 1.0 if quarter * 0.25 <= phase < (quarter + 1) * 0.25 else 0.0
        elif driver == "hcsr04":
            max_cm = s.get("params", {}).get("max_cm", 200)
            thr = _first_threshold(cfg, s["id"], "trigger")
            near = (max_cm / 10.0 if thr is None else thr) - 2
            values[s["id"]] = near if 0.25 <= phase < 0.5 else float(max_cm)
    return values


def new_state(cfg, now_ms=0):
    state = {
        "cfg": cfg,
        "rooms": {},
        "values": {},
        "ticks": 0,
        "gap_max": 0,
        "net_ok": 0,
        "net_fail": 0,
        "boot_ms": now_ms,
    }
    apply_config(state, cfg)
    return state


def apply_config(state, new_cfg):
    """Replace the running document, keeping each room's engine state by room id."""
    old = state["rooms"]
    state["cfg"] = new_cfg
    state["rooms"] = {
        r["id"]: old.get(r["id"]) or {"st": engine.new_state(), "on": False, "reason": "default"}
        for r in new_cfg["rooms"]
    }


def make_report(state, device_id, now_ms):
    """Same JSON shape as firmware app.report(), plus "sim": true."""
    cfg = state["cfg"]
    readings = [
        {"sensor_id": sid, "value": v, "age_ms": max(0, now_ms - at)} for sid, (v, at) in sorted(state["values"].items())
    ]
    lights = []
    for r in cfg["rooms"]:
        rs = state["rooms"][r["id"]]
        lights.append({"room_id": r["id"], "on": rs["on"], "reason": rs["reason"]})
    events = [{"type": "boot", "age_ms": 0}] if state["net_ok"] == 0 else []
    return {
        "device_id": device_id,
        "config_version": cfg.get("version", 0),
        "uptime_ms": now_ms - state["boot_ms"],
        "heap_free": -1,
        "readings": readings,
        "lights": lights,
        "events": events,
        "diag": {
            "ticks": state["ticks"],
            "max_gap_ms": state["gap_max"],
            "net_ok": state["net_ok"],
            "net_fail": state["net_fail"],
            "hc_fails": 0,
            "mem_free": -1,
        },
        "sim": True,
    }


def _now_ms():
    return int(time.monotonic() * 1000)


async def run(host, port, token, device_id="casa-sala", period_s=40.0, outage=None, seconds=None, out=print, cfg=None):
    if cfg is None:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg["version"] = 0  # report version 0 so the first sync pulls the server's document
    t0 = _now_ms()
    state = new_state(cfg, t0)
    stats = {"syncs_ok": 0, "net_fail": 0, "cfg_version": cfg.get("version", 0)}
    headers = {"X-Device-Token": token}

    def elapsed_s():
        return (_now_ms() - t0) / 1000.0

    async def control():
        last = _now_ms()
        while True:
            now = _now_ms()
            state["gap_max"] = max(state["gap_max"], now - last)
            last = now
            state["ticks"] += 1
            for sid, v in sim_values(state["cfg"], (now - t0) / 1000.0, period_s).items():
                state["values"][sid] = (v, now)
            values = {sid: v for sid, (v, _) in state["values"].items()}
            for r in state["cfg"]["rooms"]:
                rs = state["rooms"][r["id"]]
                on, reason = engine.evaluate(r, values, rs["st"], now)
                if on != rs["on"] or reason != rs["reason"]:
                    out("sim light %d %d %s" % (r["id"], 1 if on else 0, reason))
                rs["on"] = on
                rs["reason"] = reason
            await asyncio.sleep(CONTROL_MS / 1000.0)

    async def network():
        in_outage = False
        pending_ok = False
        while True:
            if outage is not None and outage[0] <= elapsed_s() < outage[0] + outage[1]:
                if not in_outage:
                    in_outage = True
                    pending_ok = True
                    out("sim sin red")
                await asyncio.sleep(CONTROL_MS / 1000.0)
                continue
            in_outage = False
            try:
                status, obj = await httpmini.request(
                    host,
                    port,
                    "POST",
                    "/api/device/sync",
                    obj=make_report(state, device_id, _now_ms()),
                    headers=headers,
                    timeout_s=3,
                )
                if status == 200:
                    state["net_ok"] += 1
                    stats["syncs_ok"] += 1
                    if pending_ok:
                        pending_ok = False
                        out("sim red ok")
                    if obj and obj.get("config"):
                        out("sim cfg v=%s" % obj["config"].get("version"))
                        apply_config(state, obj["config"])
                    stats["cfg_version"] = state["cfg"].get("version", 0)
                else:
                    state["net_fail"] += 1
                    stats["net_fail"] += 1
                    out("sim net fail status %s" % status)
            except Exception as e:  # network trouble must never stop the control task
                state["net_fail"] += 1
                stats["net_fail"] += 1
                out("sim net fail %r" % (e,))
            await asyncio.sleep(state["cfg"].get("sync_ms", 1000) / 1000.0)

    tasks = [asyncio.ensure_future(control()), asyncio.ensure_future(network())]
    try:
        if seconds is None:
            await asyncio.gather(*tasks)
        else:
            await asyncio.sleep(seconds)
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return stats


def _parse_outage(text):
    try:
        start, duration = text.split(":")
        return float(start), float(duration)
    except ValueError:
        raise argparse.ArgumentTypeError("usa START:DURACIÓN en segundos, p. ej. 10:15") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Simulador de la placa casa-sala (sin hardware)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--device-id", default="casa-sala")
    parser.add_argument("--period", type=float, default=40.0, help="periodo del ciclo de sensores simulados, en segundos")
    parser.add_argument("--outage", type=_parse_outage, default=None, help="START:DURACIÓN, corte de red simulado")
    parser.add_argument("--seconds", type=float, default=None, help="termina tras N segundos (por defecto, sin fin)")
    args = parser.parse_args(argv)

    token = os.environ.get("DEVICE_TOKEN", "")
    if not token:
        print("Falta DEVICE_TOKEN: defínelo en .env o en el entorno", file=sys.stderr)
        raise SystemExit(2)

    def out(line):
        print(line, flush=True)

    try:
        asyncio.run(
            run(
                args.host,
                args.port,
                token,
                device_id=args.device_id,
                period_s=args.period,
                outage=args.outage,
                seconds=args.seconds,
                out=out,
            )
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
