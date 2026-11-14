#!/usr/bin/env python3
"""Herramienta de laptop para la placa ESP32 (envuelve mpremote).

Subcomandos: deploy, set-host, ip, watch, engine-cases.
Con --dry-run se imprime la llamada a mpremote (línea `mpremote: ...`) y no se
ejecuta nada, de modo que todo se puede probar sin placa.
"""
import argparse
import ipaddress
import json
import os
import shlex
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEPLOY_FILES = [
    "shared/engine.py",
    "shared/engine_cases.py",
    "shared/sala_config.json",
    "firmware/main.py",
    "firmware/app.py",
    "firmware/net.py",
    "firmware/drivers.py",
    "firmware/pins.py",
    "firmware/httpmini.py",
]

ENGINE_CASES_CODE = (
    "import engine_cases as c\n"
    "for n in dir(c):\n"
    "    if n.startswith('test_'):\n"
    "        getattr(c, n)()\n"
    "print('engine cases OK')"
)


def mpremote_base(port=None):
    """argv prefix to reach mpremote (reused by tools/calibrate.py in Plan 01-05)."""
    script = Path(sys.executable).parent / "mpremote"
    base = [str(script)] if script.exists() else [sys.executable, "-m", "mpremote"]
    port = port or os.environ.get("MPREMOTE_PORT")
    if port:
        base += ["connect", port]
    return base


def device_config_path():
    return Path(os.environ.get("DEVICE_CONFIG") or (ROOT / "firmware" / "device_config.json"))


def _show(argv):
    print("mpremote: " + shlex.join(argv))


def run(args, argv):
    """Run one mpremote invocation; with --dry-run only print it. Returns the exit code."""
    if args.dry_run:
        _show(argv)
        return 0
    return subprocess.call(argv, cwd=str(ROOT))


def cmd_deploy(args):
    if not args.dry_run and not (ROOT / "firmware" / "pins.py").exists():
        print("falta firmware/pins.py: ejecuta chip-id primero (Plan 01-04, D-07)", file=sys.stderr)
        return 3
    argv = mpremote_base(args.port) + ["fs", "cp"] + DEPLOY_FILES + [":"]
    cfg = device_config_path()
    if cfg.exists():
        argv += ["+", "fs", "cp", str(cfg), ":device_config.json"]
    if not args.no_reset:
        argv += ["+", "reset"]
    return run(args, argv)


def cmd_set_host(args):
    try:
        ip = str(ipaddress.IPv4Address(args.ip))
    except ValueError:
        print("IP inválida: %s" % args.ip, file=sys.stderr)
        return 2
    cfg = device_config_path()
    if cfg.exists():
        data = json.loads(cfg.read_text())
        data["backend_host"] = ip
        cfg.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        print("backend_host=%s escrito en %s" % (ip, cfg))
    if args.local_only:
        return 0
    code = (
        "import json;"
        "c=json.load(open('device_config.json'));"
        "c['backend_host']=%r;"
        "f=open('device_config.json','w');json.dump(c,f);f.close()" % ip
    )
    return run(args, mpremote_base(args.port) + ["exec", code, "+", "reset"])


def cmd_ip(args):
    try:
        out = subprocess.run(["ipconfig", "getifaddr", "en0"], capture_output=True, text=True)
        print("en0: %s" % (out.stdout.strip() or "(sin IP)"))
    except OSError as e:
        print("ipconfig no disponible: %s" % e)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        print("ruta por defecto: %s" % s.getsockname()[0])
    except OSError as e:
        print("sin ruta por defecto: %s" % e)
    finally:
        s.close()
    return 0


def cmd_watch(args):
    exec_argv = mpremote_base(args.port) + ["exec", "import app; app.run()"]
    reset_argv = mpremote_base(args.port) + ["reset"]
    if args.dry_run:
        _show(exec_argv)
        if not args.no_reset:
            _show(reset_argv)
        return 0
    out = open(args.out, "w") if args.out else None
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    proc = subprocess.Popen(
        exec_argv, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )

    def pump():
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            if out:
                out.write(line)
                out.flush()

    t = threading.Thread(target=pump, daemon=True)
    t.start()
    deadline = time.time() + args.seconds
    while time.time() < deadline and proc.poll() is None:
        time.sleep(0.1)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    t.join(timeout=2)
    if out:
        out.close()
    if not args.no_reset:
        subprocess.call(reset_argv, cwd=str(ROOT))
    return 0


def cmd_engine_cases(args):
    exec_argv = mpremote_base(args.port) + ["exec", ENGINE_CASES_CODE]
    reset_argv = mpremote_base(args.port) + ["reset"]
    if args.dry_run:
        _show(exec_argv)
        _show(reset_argv)
        return 0
    res = subprocess.run(exec_argv, cwd=str(ROOT), capture_output=True, text=True)
    text = res.stdout + res.stderr
    sys.stdout.write(text)
    if args.out:
        Path(args.out).write_text(text)
    subprocess.call(reset_argv, cwd=str(ROOT))
    if "engine cases OK" in text and "Traceback" not in text:
        return 0
    return 1


def build_parser():
    p = argparse.ArgumentParser(prog="device.py", description="Herramienta de la placa ESP32 (mpremote).")
    p.add_argument("--port", help="puerto serie (o variable MPREMOTE_PORT)")
    p.add_argument("--dry-run", action="store_true", help="imprimir la llamada a mpremote sin ejecutarla")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("deploy", help="copiar motor, casos, configuración y firmware, y reiniciar")
    d.add_argument("--no-reset", action="store_true")
    d.set_defaults(fn=cmd_deploy)

    h = sub.add_parser("set-host", help="cambiar backend_host en la placa (una sola llamada)")
    h.add_argument("ip")
    h.add_argument("--local-only", action="store_true", help="solo el archivo local")
    h.set_defaults(fn=cmd_set_host)

    i = sub.add_parser("ip", help="mostrar la IP de la laptop")
    i.set_defaults(fn=cmd_ip)

    w = sub.add_parser("watch", help="ejecutar app.run() y mostrar la salida SECONDS segundos")
    w.add_argument("seconds", type=float)
    w.add_argument("--out")
    w.add_argument("--no-reset", action="store_true")
    w.set_defaults(fn=cmd_watch)

    e = sub.add_parser("engine-cases", help="ejecutar los casos del motor en la placa")
    e.add_argument("--out")
    e.set_defaults(fn=cmd_engine_cases)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
