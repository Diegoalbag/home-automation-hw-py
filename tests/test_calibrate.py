"""tools/calibrate.py sin placa: matemática pura, documento calibrado y motor (Plan 01-06, D-09, D-11)."""
import importlib.util
import json
import re
import subprocess
import sys
import types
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
        cond = out["rooms"][0]["auto"]["trigger"][p[-2]]
        assert cond["sensor_id"] == adc_id
    cond = [c for c in out["rooms"][0]["auto"]["trigger"] if c["sensor_id"] == adc_id][0]
    assert (cond["threshold"], cond["hyst"]) == (24000, 8000)
    with pytest.raises(ValueError):
        cal.apply_ldr({"sensors": [], "rooms": []}, 1, 1)


def test_engine_follows_calibrated_document():
    document = cal.apply_ldr(cfg(), 24000, 8000)
    room = document["rooms"][0]
    ldr = [s["id"] for s in document["sensors"] if s["driver"] == "adc"][0]
    digital = [s["id"] for s in document["sensors"] if s["driver"] == "digital"]
    assert len(digital) == 1
    pir = digital[0]
    thr, hyst = 24000, 8000
    st = engine.new_state()
    # noche O movimiento (DEC-14): oscuro solo enciende por trigger
    on, reason = engine.evaluate(room, {ldr: thr - 1, pir: 0}, st, 10_000)
    assert (on, reason) == (True, "auto:trigger")
    # el LED sobre la LDR tapada sube la lectura, pero sigue dentro de la banda: sigue "oscuro"
    on, reason = engine.evaluate(room, {ldr: thr + hyst - 1, pir: 0}, st, 20_000)
    assert (on, reason) == (True, "auto:trigger")
    # luz del día (threshold + hyst + 1) y sin movimiento: tras hold_s y min_on_s apaga
    hold_ms = room["auto"]["hold_s"] * 1000
    on, reason = engine.evaluate(room, {ldr: thr + hyst + 1, pir: 0}, st, 20_000 + 1_000)
    assert (on, reason) == (True, "auto:hold")
    on, reason = engine.evaluate(room, {ldr: thr + hyst + 1, pir: 0}, st, 20_000 + hold_ms)
    assert on is False
    # claro pero con movimiento: enciende
    on, reason = engine.evaluate(room, {ldr: thr + hyst + 1, pir: 1}, st, 60_000)
    assert (on, reason) == (True, "auto:trigger")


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
    assert "Paso 3" not in src and "Paso 4" not in src


def _stub_board(monkeypatch, tmp_path):
    """Stub every board read and the deploy; point CONFIG and CALIBRATION_TXT into tmp_path."""
    config = tmp_path / "sala_config.json"
    config.write_text(CONFIG.read_text())
    calibration = tmp_path / "calibration.txt"
    monkeypatch.setattr(cal, "CONFIG", config)
    monkeypatch.setattr(cal, "CALIBRATION_TXT", calibration)
    monkeypatch.setattr(cal, "_wait", lambda prompt: None)
    monkeypatch.setattr(cal, "read_a0_raw", lambda n, port=None: [300] * 16)
    ldr_reads = iter([[8000] * 10, [9000] * 10, [40000] * 10])
    monkeypatch.setattr(cal, "read_ldr", lambda *a, **k: next(ldr_reads))
    monkeypatch.setattr(
        cal, "load_pins",
        lambda: types.SimpleNamespace(VARIANT="ESP8266EX", BOARD="NodeMCU", LDR=0, LIGHT_SALA=5),
    )
    calls = []

    def fake_call(argv, **kwargs):
        calls.append(argv)
        return 0

    monkeypatch.setattr(cal.subprocess, "call", fake_call)
    return config, calibration, calls


def test_main_writes_the_ldr_band_and_deploys(monkeypatch, tmp_path, capsys):
    config, calibration, calls = _stub_board(monkeypatch, tmp_path)
    assert cal.main([]) == 0
    out = capsys.readouterr().out
    assert "threshold=24000 hyst=8000" in out
    assert "banda LDR sensor=1 desde=24000 hasta=32000" in out
    assert "calibrado" in out
    doc = json.loads(config.read_text())
    cond = [c for c in doc["rooms"][0]["auto"]["trigger"] if c["sensor_id"] == 1][0]
    assert (cond["threshold"], cond["hyst"]) == (24000, 8000)
    keys = [line.split("=", 1)[0] for line in calibration.read_text().splitlines()]
    assert keys == [
        "fecha", "variante", "placa", "a0_raw", "a0_divisor", "variante_ldr",
        "dark_off", "dark_on", "bright", "threshold", "hyst",
    ]
    assert len(calls) == 1 and calls[0][-1] == "deploy"


def test_main_dry_run_writes_nothing_and_never_deploys(monkeypatch, tmp_path, capsys):
    config, calibration, calls = _stub_board(monkeypatch, tmp_path)
    before = config.read_bytes()
    assert cal.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "dry-run: nada escrito" in out
    assert "threshold=24000 hyst=8000" in out
    assert config.read_bytes() == before
    assert not calibration.exists()
    assert calls == []
