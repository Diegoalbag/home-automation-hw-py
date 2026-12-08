#!/usr/bin/env python3
"""Calibración de la LDR y prueba del módulo IR de obstáculos en la placa ESP8266 (Plan 01-06).

Orden, con la placa conectada por USB:
  0. prueba segura de A0 con un divisor de prueba (decide la variante de cableado de la LDR);
  1. LDR tapada con la luz apagada y encendida, y destapada -> umbral e histéresis;
  2. mano dentro y fuera frente al módulo IR (comprobación; un desajuste es solo un aviso).
Las funciones puras (a0_has_divider, ldr_threshold, hand_straddles, apply_ldr) no tocan la placa (D-11).
Las lecturas de la placa usan mpremote_base() de tools/device.py y las constantes de firmware/pins.py.
"""
import argparse
import ast
import copy
import importlib.util
import json
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "shared" / "sala_config.json"
CALIBRATION_TXT = ROOT / "docs" / "evidence" / "calibration.txt"

HYST_FLOOR = 256  # cuatro pasos de 64 del ADC de 10 bits, en unidades de read_u16 (A16)

MSG = {
    3: "lectura invertida: revisa el divisor del LDR (con el módulo KY-018, intercambia los cables del medio y de −)",
    4: "el LED ilumina el LDR: blíndalo o reoriéntalo",
    5: "lectura de A0 fuera de rango: revisa el divisor de prueba",
}


class CalibrationError(Exception):
    """Calibración rechazada; `code` es el código de salida del programa (3, 4 o 5)."""

    def __init__(self, code, message=None):
        self.code = code
        self.message = message or MSG.get(code, "error de calibración")
        super().__init__(self.message)


# ---------------------------------------------------------------- parte pura


def a0_has_divider(raw):
    """raw = mediana de ADC(0).read() (0-1024) con el divisor de prueba.

    Por debajo de 150 el divisor de prueba está mal (código 5); por debajo de 600 la placa divide A0
    (variante A de la LDR); si no, A0 está desnudo (variante B).
    """
    if raw < 150:
        raise CalibrationError(5)
    return raw < 600


def ldr_threshold(dark_off, dark_on, bright):
    """(threshold, hyst) en unidades de read_u16 a partir de las tres medianas de la LDR."""
    gap = bright - dark_off
    if gap <= 0:
        raise CalibrationError(3)
    threshold = dark_off + gap / 2
    hyst = max(gap * 0.25, 1.5 * (dark_on - dark_off), HYST_FLOOR)
    threshold = int(round(threshold))
    hyst = int(round(hyst))
    # El motor suelta la condición "oscuro" en threshold + hyst: ahí debe seguir siendo más oscuro que
    # "bright", y la luz del propio LED sobre la LDR tapada (dark_on) nunca debe alcanzarlo.
    if threshold + hyst >= bright or dark_on >= threshold + hyst:
        raise CalibrationError(4)
    return threshold, hyst


def hand_straddles(inside, outside):
    """True si el módulo IR ve la mano dentro (1) y no la ve fuera (0)."""
    return int(round(inside)) == 1 and int(round(outside)) == 0


def _adc_sensor(config):
    for s in config.get("sensors", []):
        if s.get("driver") == "adc":
            return s
    raise ValueError("el documento no tiene un sensor adc")


def apply_ldr(config, threshold, hyst):
    """Copia del documento con solo threshold y hyst de la condición `require` del sensor adc cambiados."""
    out = copy.deepcopy(config)
    sid = _adc_sensor(out)["id"]
    for room in out.get("rooms", []):
        for c in room.get("auto", {}).get("require", []):
            if c.get("sensor_id") == sid:
                c["threshold"] = threshold
                c["hyst"] = hyst
                return out
    raise ValueError("falta la condición require del sensor adc %s" % sid)


# -------------------------------------------------------------- parte de la placa


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_device():
    return _load("casa_device_tool", ROOT / "tools" / "device.py")


def load_pins():
    path = ROOT / "firmware" / "pins.py"
    if not path.exists():
        print("falta firmware/pins.py: ejecuta chip-id (Plan 01-05)", file=sys.stderr)
        raise SystemExit(2)
    return _load("casa_pins", path)


def _run_board(code, port):
    device = load_device()
    argv = device.mpremote_base(port) + ["exec", code]
    res = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    out = res.stdout + res.stderr
    if res.returncode != 0 or "Traceback" in out:
        print("la placa no respondió a mpremote:\n" + out.strip(), file=sys.stderr)
        raise SystemExit(6)
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith("["):
            return ast.literal_eval(line)
    print("la placa no devolvió lecturas:\n" + out.strip(), file=sys.stderr)
    raise SystemExit(6)


def read_a0_raw(n, port=None):
    """n lecturas de ADC(0).read() (0-1024), ADC por número de canal, sin Pin (ESP8266)."""
    pins = load_pins()
    code = (
        "from machine import ADC;import time;a=ADC(%d);"
        "print([(a.read(),time.sleep_ms(20))[0] for _ in range(%d)])" % (int(pins.LDR), int(n))
    )
    return _run_board(code, port)


def read_ldr(n, light_on, active_high=True, port=None):
    """n medias de 64 lecturas de read_u16() con la luz de la sala encendida o apagada."""
    pins = load_pins()
    on_level = 1 if active_high else 0
    level = on_level if light_on else 1 - on_level
    code = (
        "from machine import Pin, ADC;import time;"
        "p=Pin(%d, Pin.OUT);p.value(%d);time.sleep_ms(400);a=ADC(%d);r=[]\n"
        "for _ in range(%d):\n"
        "    t=0\n"
        "    for _ in range(64):\n"
        "        t+=a.read_u16()\n"
        "    r.append(t//64)\n"
        "    time.sleep_ms(30)\n"
        "p.value(%d)\n"
        "print(r)" % (int(pins.LIGHT_SALA), level, int(pins.LDR), int(n), 1 - on_level)
    )
    return _run_board(code, port)


def read_obst(n, port=None):
    """n lecturas del módulo IR por el mismo driver del firmware: Digital(IR_OBST, invert=True), 1 = obstáculo."""
    pins = load_pins()
    code = (
        "import drivers, time;d=drivers.Digital(%d, invert=True);"
        "print([(d.read(1000000),time.sleep_ms(50))[0] for _ in range(%d)])" % (int(pins.IR_OBST), int(n))
    )
    return _run_board(code, port)


def _median(xs):
    return statistics.median(xs)


def _wait(prompt):
    try:
        input(prompt + " ")
    except EOFError:
        raise SystemExit(1)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Calibra la LDR y comprueba el módulo IR de obstáculos (Plan 01-06).")
    ap.add_argument("--dry-run", action="store_true", help="mostrar los resultados sin escribir ni desplegar")
    ap.add_argument("--port", help="puerto serie (o variable MPREMOTE_PORT)")
    args = ap.parse_args(argv)

    config = json.loads(CONFIG.read_text())
    adc_id = _adc_sensor(config)["id"]
    active_high = bool(config["rooms"][0]["light"].get("active_high", True))
    pins = load_pins()

    try:
        _wait(
            "Paso 0. Conecta SOLO el divisor de prueba en A0 (3V3 - 10 kOhm - A0 - 3,3 kOhm o 3,9 kOhm - GND; "
            "vale 3 kOhm), sin la LDR, y pulsa Enter"
        )
        a0 = int(_median(read_a0_raw(16, args.port)))
        divider = a0_has_divider(a0)
        variant = "A" if divider else "B"
        print("A0 con el divisor de prueba: %d (placa con divisor: %s) -> variante %s" % (a0, "sí" if divider else "no", variant))
        if divider:
            print("Cableado de la LDR, variante A: 3V3 - LDR - A0 - 10 kOhm - GND.")
            print("  Con el módulo KY-018: S -> A0, pin del medio -> GND, pin − -> 3V3 (más luz = lectura mayor).")
        else:
            print("Cableado de la LDR, variante B: 3V3 - 27 kOhm - LDR - A0 - 10 kOhm - GND.")
        _wait("Quita el divisor de prueba, conecta la LDR así y pulsa Enter")

        _wait("Paso 1. Cubre la LDR por completo y pulsa Enter")
        dark_off = int(_median(read_ldr(10, False, active_high, args.port)))
        dark_on = int(_median(read_ldr(10, True, active_high, args.port)))
        _wait("Paso 2. Destapa la LDR con la luz normal de la sala y pulsa Enter")
        bright = int(_median(read_ldr(10, False, active_high, args.port)))
        print("dark_off=%d dark_on=%d bright=%d" % (dark_off, dark_on, bright))
        threshold, hyst = ldr_threshold(dark_off, dark_on, bright)
    except CalibrationError as e:
        print(e.message, file=sys.stderr)
        return e.code

    _wait("Paso 3. Pon la mano dentro de la sala, frente al módulo IR de obstáculos, y pulsa Enter")
    inside = int(round(_median(read_obst(10, args.port))))
    _wait("Paso 4. Saca la mano y pulsa Enter")
    outside = int(round(_median(read_obst(10, args.port))))
    obst_ok = hand_straddles(inside, outside)
    print("módulo IR: con la mano=%d, sin la mano=%d" % (inside, outside))
    if not obst_ok:
        print("AVISO: el módulo IR no distingue la mano (esperado 1 dentro y 0 fuera): gira el potenciómetro de "
              "distancia del módulo y repite; no es un fallo de la calibración.")

    print("threshold=%d hyst=%d" % (threshold, hyst))
    print("banda LDR sensor=%d desde=%d hasta=%d" % (adc_id, threshold, threshold + hyst))

    if args.dry_run:
        print("dry-run: nada escrito")
        print("calibrado")
        return 0

    new_cfg = apply_ldr(config, threshold, hyst)
    CONFIG.write_text(json.dumps(new_cfg, indent=2, ensure_ascii=False) + "\n")
    CALIBRATION_TXT.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "fecha=%s" % datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "variante=%s" % pins.VARIANT,
        "placa=%s" % pins.BOARD,
        "a0_raw=%d" % a0,
        "a0_divisor=%s" % ("si" if divider else "no"),
        "variante_ldr=%s" % variant,
        "dark_off=%d" % dark_off,
        "dark_on=%d" % dark_on,
        "bright=%d" % bright,
        "threshold=%d" % threshold,
        "hyst=%d" % hyst,
        "obst_inside=%d" % inside,
        "obst_outside=%d" % outside,
        "obstaculo_ok=%s" % ("si" if obst_ok else "no"),
    ]
    CALIBRATION_TXT.write_text("\n".join(lines) + "\n")
    print("calibrado")

    cmd = [sys.executable, str(ROOT / "tools" / "device.py")]
    if args.port:
        cmd += ["--port", args.port]
    cmd.append("deploy")
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())
