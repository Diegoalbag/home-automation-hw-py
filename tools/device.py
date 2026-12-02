#!/usr/bin/env python3
"""Herramienta de laptop para la placa ESP8266 (envuelve mpremote).

Subcomandos: deploy, compile, token, set-host, ip, watch, engine-cases.
Con --dry-run se imprime la llamada a mpremote (línea `mpremote: ...`) y no se
ejecuta nada, de modo que todo se puede probar sin placa.
"""
import argparse
import ipaddress
import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Módulos que se despliegan en la raíz de la placa (importables por nombre).
MODULES = [
    "shared/engine.py",
    "shared/engine_cases.py",
    "firmware/app.py",
    "firmware/net.py",
    "firmware/drivers.py",
    "firmware/pins.py",
    "firmware/httpmini.py",
    "firmware/cfgstore.py",
]
# Archivos que se copian tal cual; main.py se queda como fuente porque la placa lo ejecuta al arrancar.
PLAIN = ["shared/sala_config.json", "firmware/main.py"]

# Formato en que se envían los módulos (DEC-07, ruta del compilador): "py" = ruta c, sin compilador
# (predeterminada); "mpy" = rutas a o b, bytecode de mpy-cross 1.29.0.
SHIP = "py"

MPY_DIR = ROOT / "firmware" / "bin" / "mpy"
MPY_CROSS_DEFAULT = ROOT / "firmware" / "bin" / "micropython-1.29.0" / "mpy-cross" / "build" / "mpy-cross"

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


def ship_format():
    """`py` o `mpy`: CASA_SHIP (para pruebas) manda sobre la constante SHIP."""
    env = os.environ.get("CASA_SHIP")
    return env if env in ("mpy", "py") else SHIP


def module_name(src):
    return Path(src).stem


def mpy_cross_path():
    """MPY_CROSS del entorno, o la compilación oficial (ruta a), o mpy-cross en el PATH (ruta b)."""
    env = os.environ.get("MPY_CROSS")
    if env:
        return env
    if MPY_CROSS_DEFAULT.exists():
        return str(MPY_CROSS_DEFAULT)
    return shutil.which("mpy-cross")


def mpy_cross_version(path):
    """Línea de --version solo si es MicroPython v1.29.0 con bytecode mpy v6.3; si no, None."""
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    line = (out.stdout + out.stderr).strip()
    if "v1.29.0" in line and "mpy v6.3" in line:
        return line
    return None


def compile_modules(out_dir, dry_run=False):
    """Compila cada módulo existente a .mpy en out_dir. Devuelve la cantidad, o None si falta el compilador."""
    out_dir = Path(out_dir)
    mpy = mpy_cross_path()
    if dry_run:
        for src in MODULES:
            name = module_name(src)
            argv = [mpy or "mpy-cross", "-s", name + ".py", "-o", str(out_dir / (name + ".mpy")), src]
            print("mpy-cross: " + shlex.join(argv))
        return len(MODULES)
    if not mpy or not mpy_cross_version(mpy):
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for src in MODULES:
        if not (ROOT / src).exists():
            continue
        name = module_name(src)
        argv = [mpy, "-s", name + ".py", "-o", str(out_dir / (name + ".mpy")), src]
        if subprocess.call(argv, cwd=str(ROOT)) != 0:
            return None
        n += 1
    return n


def stale_code(ext):
    """Fragmento de MicroPython (una sola línea) que borra los `<módulo>.<ext>` que existan en la placa.

    El importador prefiere .py sobre .mpy, así que un .py viejo taparía a un .mpy nuevo.
    Una sola línea para que `--dry-run` imprima la llamada completa en una línea; borra solo
    lo que `os.listdir()` ve, así no necesita try/except.
    """
    names = ", ".join(json.dumps(module_name(m) + "." + ext) for m in MODULES)
    return "import os;[os.remove(f) for f in (%s) if f in os.listdir()]" % names


def _show(argv):
    print("mpremote: " + shlex.join(argv))


def run(args, argv):
    """Run one mpremote invocation; with --dry-run only print it. Returns the exit code."""
    if args.dry_run:
        _show(argv)
        return 0
    return subprocess.call(argv, cwd=str(ROOT))


def cmd_compile(args):
    n = compile_modules(args.out_dir, args.dry_run)
    if n is None:
        print("falta mpy-cross: ruta del compilador en DEC-07 (Plan 01-04)", file=sys.stderr)
        return 4
    print("compilado %d módulos" % n)
    return 0


def cmd_deploy(args):
    if not args.dry_run and not (ROOT / "firmware" / "pins.py").exists():
        print("falta firmware/pins.py: ejecuta chip-id primero (Plan 01-05, D-07)", file=sys.stderr)
        return 3
    fmt = ship_format()
    if fmt == "mpy":
        if compile_modules(MPY_DIR, args.dry_run) is None:
            print("falta mpy-cross: ruta del compilador en DEC-07 (Plan 01-04)", file=sys.stderr)
            return 4
        files = [str((MPY_DIR / (module_name(m) + ".mpy")).relative_to(ROOT)) for m in MODULES]
        stale = stale_code("py")
    else:
        files = list(MODULES)
        stale = stale_code("mpy")
    argv = mpremote_base(args.port) + ["exec", stale, "+", "fs", "cp"] + files + PLAIN + [":"]
    cfg = device_config_path()
    if cfg.exists():
        argv += ["+", "fs", "cp", str(cfg), ":device_config.json"]
    if not args.no_reset:
        argv += ["+", "reset"]
    return run(args, argv)


def env_file_path():
    """Archivo de entorno del repo (git-ignorado); CASA_ENV_FILE lo reemplaza, para las pruebas."""
    env = os.environ.get("CASA_ENV_FILE")
    return Path(env) if env else ROOT / ".env"


def _env_keys(text):
    keys = set()
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            keys.add(s.split("=", 1)[0].strip())
    return keys


def _env_get(text, key):
    for line in text.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return None


def cmd_token(args):
    """Genera (o revisa) el token del dispositivo sin imprimirlo nunca (D-13)."""
    cfg_path = device_config_path()
    env_path = env_file_path()
    if not cfg_path.exists():
        print("falta la configuración del dispositivo (copia device_config.example.json)", file=sys.stderr)
        return 2
    if not env_path.exists():
        print("falta el archivo de entorno con las URLs de la base de datos (puerta del plan 01-01)", file=sys.stderr)
        return 2
    dev = json.loads(cfg_path.read_text())
    env_text = env_path.read_text()
    keys = ", ".join(sorted(_env_keys(env_text)))
    current = dev.get("device_token")
    if args.check:
        if not current or current == "CHANGE-ME":
            print("token sin generar en la configuración del dispositivo", file=sys.stderr)
            return 1
        if _env_get(env_text, "DEVICE_TOKEN") != current:
            print("el DEVICE_TOKEN del archivo de entorno no coincide con el de la placa", file=sys.stderr)
            return 1
        missing = [k for k in ("DATABASE_URL", "TEST_DATABASE_URL") if k not in _env_keys(env_text)]
        if missing:
            print("faltan claves en el archivo de entorno: %s" % ", ".join(missing), file=sys.stderr)
            return 1
        print("token ok")
        print("claves: %s" % keys)
        return 0
    if args.dry_run:
        print("token: dry-run, nada escrito")
        return 0
    generated = not current or current == "CHANGE-ME"
    token = secrets.token_urlsafe(24) if generated else current
    if generated:
        dev["device_token"] = token
        cfg_path.write_text(json.dumps(dev, indent=2, ensure_ascii=False) + "\n")
    lines = env_text.splitlines(keepends=True)
    out, done = [], False
    for line in lines:
        if line.startswith("DEVICE_TOKEN="):
            nl = "\n" if line.endswith("\n") else ""
            out.append("DEVICE_TOKEN=%s%s" % (token, nl))
            done = True
        else:
            out.append(line)
    if not done:
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.append("DEVICE_TOKEN=%s\n" % token)
    new_text = "".join(out)
    if new_text != env_text:
        env_path.write_text(new_text)
    print("token listo" if generated else "token ya existente")
    print("claves: %s" % ", ".join(sorted(_env_keys(new_text))))
    return 0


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
    p = argparse.ArgumentParser(prog="device.py", description="Herramienta de la placa ESP8266 (mpremote).")
    p.add_argument("--port", help="puerto serie (o variable MPREMOTE_PORT)")
    p.add_argument("--dry-run", action="store_true", help="imprimir la llamada a mpremote sin ejecutarla")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("deploy", help="copiar motor, casos, configuración y firmware, y reiniciar")
    d.add_argument("--no-reset", action="store_true")
    d.set_defaults(fn=cmd_deploy)

    c = sub.add_parser("compile", help="compilar los módulos a .mpy con mpy-cross 1.29.0 (rutas a y b)")
    c.add_argument("--out-dir", default=str(MPY_DIR))
    c.set_defaults(fn=cmd_compile)

    k = sub.add_parser("token", help="generar el token del dispositivo en la configuración y el archivo de entorno")
    k.add_argument("--check", action="store_true", help="solo comprobar; imprime nombres de claves, nunca valores")
    k.set_defaults(fn=cmd_token)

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
