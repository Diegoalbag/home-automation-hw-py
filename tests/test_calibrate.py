"""tools/calibrate.py sin placa: matemática pura, documento calibrado y motor (Plan 01-06, D-09, D-11)."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from shared import engine

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "shared" / "sala_config.json"


def _load_calibrate():
    spec = importlib.util.spec_from_file_location("casa_calibrate", ROOT / "tools" / "calibrate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cal = _load_calibrate()


def cfg():
    return json.loads(CONFIG.read_text())


def test_threshold_math():
    assert cal.ldr_threshold(8000, 9000, 40000) == (24000, 8000)
    for dark_off, dark_on, bright in [
        (8000, 9000, 40000),
        (10000, 10000, 11000),
        (2000, 5000, 60000),
        (12000, 9000, 30000),
    ]:
        threshold, hyst = cal.ldr_threshold(dark_off, dark_on, bright)
        assert isinstance(threshold, int) and isinstance(hyst, int)
        assert dark_on < threshold + hyst, "la luz del LED no puede soltar la condición oscura"
        assert threshold + hyst < bright
        assert dark_off < threshold


def test_hyst_floor_four_adc_steps():
    assert cal.ldr_threshold(10000, 10000, 11000) == (10500, 256)
    assert cal.HYST_FLOOR == 4 * 64


def test_inverted_reading_exit_3():
    with pytest.raises(cal.CalibrationError) as e:
        cal.ldr_threshold(40000, 41000, 8000)
    assert e.value.code == 3
    with pytest.raises(cal.CalibrationError) as e:
        cal.ldr_threshold(8000, 8000, 8000)
    assert e.value.code == 3


def test_led_leak_exit_4():
    with pytest.raises(cal.CalibrationError) as e:
        cal.ldr_threshold(8000, 30000, 40000)
    assert e.value.code == 4


def test_a0_divider_classification():
    assert cal.a0_has_divider(297) is True
    assert cal.a0_has_divider(254) is True  # divisor de prueba de 3 kOhm medido en la placa
    assert cal.a0_has_divider(940) is False
    assert cal.a0_has_divider(600) is False
    with pytest.raises(cal.CalibrationError) as e:
        cal.a0_has_divider(40)
    assert e.value.code == 5


def test_hand_straddles():
    # módulo IR de obstáculos (DEC-11): 1 con la mano dentro, 0 fuera
    assert cal.hand_straddles(1, 0) is True
    assert cal.hand_straddles(1.0, 0.0) is True
    assert cal.hand_straddles(0, 0) is False
    assert cal.hand_straddles(1, 1) is False
    assert cal.hand_straddles(0, 1) is False


def test_apply_ldr_changes_only_two_values():
    original = cfg()
    snapshot = json.loads(json.dumps(original))
    out = cal.apply_ldr(original, 24000, 8000)
    assert original == snapshot, "apply_ldr no debe tocar su entrada"
    adc_id = [s["id"] for s in out["sensors"] if s["driver"] == "adc"][0]
    changed = []

    def walk(a, b, path):
        if isinstance(a, dict):
            assert set(a) == set(b)
            for k in a:
                walk(a[k], b[k], path + [k])
        elif isinstance(a, list):
            assert len(a) == len(b)
            for i, (x, y) in enumerate(zip(a, b)):
                walk(x, y, path + [i])
        elif a != b:
            changed.append(tuple(path))

    walk(snapshot, out, [])
    assert sorted(p[-1] for p in changed) == ["hyst", "threshold"]
    for p in changed:
        cond = out["rooms"][0]["auto"]["require"][p[-2]]
        assert cond["sensor_id"] == adc_id
    cond = [c for c in out["rooms"][0]["auto"]["require"] if c["sensor_id"] == adc_id][0]
    assert (cond["threshold"], cond["hyst"]) == (24000, 8000)
    with pytest.raises(ValueError):
        cal.apply_ldr({"sensors": [], "rooms": []}, 1, 1)


def test_engine_follows_calibrated_document():
    document = cal.apply_ldr(cfg(), 24000, 8000)
    room = document["rooms"][0]
    ldr = [s["id"] for s in document["sensors"] if s["driver"] == "adc"][0]
    pir, obst = [s["id"] for s in document["sensors"] if s["driver"] == "digital"]
    thr, hyst = 24000, 8000
    st = engine.new_state()
    # oscuro más obstáculo: enciende por trigger
    on, reason = engine.evaluate(room, {ldr: thr - 1, pir: 0, obst: 1}, st, 10_000)
    assert (on, reason) == (True, "auto:trigger")
    # el LED sobre la LDR tapada sube la lectura, pero sigue dentro de la banda: no se suelta
    on, reason = engine.evaluate(room, {ldr: thr + hyst - 1, pir: 0, obst: 1}, st, 20_000)
    assert on is True
    # luz del día (threshold + hyst + 1): apaga pasado min_on_s
    on, reason = engine.evaluate(room, {ldr: thr + hyst + 1, pir: 0, obst: 0}, st, 40_000)
    assert on is False
    # claro y con obstáculo: sigue apagada
    on, _ = engine.evaluate(room, {ldr: thr + hyst + 1, pir: 0, obst: 1}, st, 60_000)
    assert on is False


def test_cli_help_and_board_code_uses_pins():
    out = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "calibrate.py"), "--help"],
        capture_output=True, text=True, timeout=30,
    )
    assert out.returncode == 0 and "--dry-run" in out.stdout
    src = (ROOT / "tools" / "calibrate.py").read_text()
    assert "mpremote_base" in src
    assert re.search(r"ADC\(%d\)", src) and "read_u16()" in src
    assert "attn" not in src.lower()
    assert "HCSR04" not in src and "Hcsr04" not in src
