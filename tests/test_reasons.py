"""Spanish reason texts (LIVE-03), built from shared/sala_config.json so thresholds are never hardcoded."""
import json
from pathlib import Path

import pytest

from backend.app.reasons import NEG_OP, OP_TEXT, cond_text, fmt_num, reason_text

CFG = json.loads((Path(__file__).resolve().parents[1] / "shared" / "sala_config.json").read_text(encoding="utf-8"))
SALA = CFG["rooms"][0]
SENSOR_DEFS = {s["id"]: s for s in CFG["sensors"]}
LUM, MOV = 1, 2
# Night OR movement (DEC-14): nothing is required, the LDR (`<`) and the PIR (`==`) are the two triggers.
assert SALA["auto"]["require"] == []
REQ, TRIG0 = SALA["auto"]["trigger"]
assert REQ["sensor_id"] == LUM and TRIG0["sensor_id"] == MOV
LUM_T = REQ["threshold"]
LUM_H = REQ["hyst"]


def sensors(lum=None, mov=None):
    values = {LUM: lum, MOV: mov}
    return {i: {"id": i, "name": SENSOR_DEFS[i]["name"], "value": values[i]} for i in SENSOR_DEFS}


def _rule(rid, role, pos, c):
    return {"id": rid, "role": role, "position": pos, "sensor_id": c["sensor_id"], "op": c["op"],
            "threshold": c["threshold"], "hysteresis": c["hyst"]}


def room(code, on=True, with_rules=True, legacy=False):
    """The Sala as configured (both triggers); legacy=True is the old "dark AND movement" shape,
    with the LDR as the single `require` rule, which the engine and the texts still support."""
    rules = []
    if with_rules:
        if legacy:
            rules = [_rule(10, "require", 0, REQ), _rule(20, "trigger", 0, TRIG0)]
        else:
            rules = [_rule(10, "trigger", 0, REQ), _rule(11, "trigger", 1, TRIG0)]
    return {"id": 1, "light_on": on, "light_reason": code, "hold_s": SALA["auto"]["hold_s"], "rules": rules}


def test_fmt_num_cases():
    assert fmt_num(16000.0) == "16000"
    assert fmt_num(16000) == "16000"
    assert fmt_num(12.5) == "12,5"
    assert fmt_num(None) == "—"
    assert fmt_num(0) == "0"
    assert fmt_num(-3.0) == "-3"
    assert fmt_num(12.25, precise=True) == "12,25"
    assert fmt_num(12.5, precise=True) == "12,5"


def test_symbol_tables_cover_every_operator():
    assert set(OP_TEXT) == set(NEG_OP) == {"<", "<=", ">", ">=", "=="}
    assert OP_TEXT["<="] == "≤" and NEG_OP["<"] == "≥" and NEG_OP["=="] == "≠"


def test_no_report_means_no_data_text():
    assert reason_text(room(None, on=None), sensors()) == "Sin datos del dispositivo"
    assert reason_text(room("auto:idle", on=None), sensors(lum=30000)) == "Sin datos del dispositivo"


def test_manual_and_default_codes():
    assert reason_text(room("manual"), sensors()) == "Manual desde la app"
    assert reason_text(room("default", on=False, with_rules=False), sensors()) == "Sin regla automática: estado por defecto"


def test_trigger_dark_alone_says_it_is_dark():
    text = reason_text(room("auto:trigger"), sensors(lum=LUM_T - 4000, mov=0))
    assert text == "Auto: está oscuro (luminosidad %d < umbral %d)" % (LUM_T - 4000, LUM_T)


def test_trigger_movement_alone_in_daylight():
    assert reason_text(room("auto:trigger"), sensors(lum=LUM_T + LUM_H + 5000, mov=1)) == "Auto: movimiento detectado"


def test_trigger_dark_wins_by_position_when_both_hold():
    text = reason_text(room("auto:trigger"), sensors(lum=1000, mov=1))
    assert text == "Auto: está oscuro (luminosidad 1000 < umbral %d)" % LUM_T


def test_trigger_names_requires_and_the_first_trigger():
    text = reason_text(room("auto:trigger", legacy=True), sensors(lum=LUM_T - 4000, mov=1))
    assert text == "Auto: luminosidad %d < umbral %d y movimiento 1 = umbral 1" % (LUM_T - 4000, LUM_T)


def test_first_trigger_by_position_wins_when_several_hold():
    # Inline room: the real require rule, then trigger position 0 on a synthetic sensor 9 and position 1 on the PIR.
    r = room("auto:trigger", legacy=True)
    r["rules"] = [x for x in r["rules"] if x["role"] == "require"] + [
        {"id": 30, "role": "trigger", "position": 0, "sensor_id": 9, "op": "==", "threshold": 1, "hysteresis": 0},
        {"id": 31, "role": "trigger", "position": 1, "sensor_id": MOV, "op": "==", "threshold": 1, "hysteresis": 0},
    ]
    values = sensors(lum=1000, mov=1)
    values[9] = {"id": 9, "name": "Puerta", "value": 1}
    both = reason_text(r, values)
    assert "puerta" in both and "movimiento" not in both
    values[9]["value"] = 0
    second = reason_text(r, values)
    assert second == "Auto: luminosidad 1000 < umbral %d y movimiento 1 = umbral 1" % LUM_T


def test_hysteresis_band_names_the_release_value():
    value = LUM_T + 1000  # above the threshold, below threshold + hysteresis
    assert LUM_T < value < LUM_T + LUM_H
    expected = "luminosidad %d < %d (umbral %d con histéresis %d)" % (value, LUM_T + LUM_H, LUM_T, LUM_H)
    assert expected in reason_text(room("auto:trigger"), sensors(lum=value, mov=0))
    assert expected in reason_text(room("auto:trigger", legacy=True), sensors(lum=value, mov=1))


def test_cond_text_band_for_greater_than_releases_below_the_threshold():
    c = {"op": ">", "threshold": 100, "hyst": 10}
    assert cond_text(c, "Temperatura", 95, True) == "temperatura 95 > 90 (umbral 100 con histéresis 10)"
    assert cond_text(c, "Temperatura", 120, True) == "temperatura 120 > umbral 100"
    assert cond_text(c, "Temperatura", 95, False) == "temperatura 95 > umbral 100"


def test_idle_equal_to_the_threshold_uses_the_strict_comparison():
    assert reason_text(room("auto:idle", on=False, legacy=True), sensors(lum=LUM_T)) == "Auto: luminosidad %d ≥ umbral %d" % (LUM_T, LUM_T)


def test_idle_first_failing_require():
    assert reason_text(room("auto:idle", on=False, legacy=True), sensors(lum=30000)) == "Auto: luminosidad 30000 ≥ umbral %d" % LUM_T


def test_idle_lists_every_trigger():
    text = reason_text(room("auto:idle", on=False), sensors(lum=30000, mov=0))
    assert text == "Auto: ningún disparador activo (luminosidad 30000 ≥ umbral %d, movimiento 0 ≠ umbral 1)" % LUM_T


def test_idle_with_requires_holding_lists_every_trigger():
    text = reason_text(room("auto:idle", on=False, legacy=True), sensors(lum=1000, mov=0))
    assert text == "Auto: ningún disparador activo (movimiento 0 ≠ umbral 1)"


def test_idle_with_missing_require_value_waits_for_readings():
    assert reason_text(room("auto:idle", on=False, legacy=True), sensors()) == "Auto: esperando lecturas"


def test_missing_trigger_values_print_a_dash():
    text = reason_text(room("auto:idle", on=False), sensors())
    assert text == "Auto: ningún disparador activo (luminosidad — ≥ umbral %d, movimiento — ≠ umbral 1)" % LUM_T


def test_idle_without_rules_waits_for_readings():
    assert reason_text(room("auto:idle", on=False, with_rules=False), sensors()) == "Auto: esperando lecturas"


def test_hold_and_dwell_codes():
    assert reason_text(room("auto:hold"), sensors()) == "Auto: encendida %d s tras la última activación" % SALA["auto"]["hold_s"]
    assert reason_text(room("auto:dwell", on=False), sensors()) == "Auto: esperando el tiempo mínimo entre cambios"


def test_unknown_code_is_shown_as_is():
    assert reason_text(room("rarísimo"), sensors()) == "Estado: rarísimo"


@pytest.mark.parametrize("code", ["auto:trigger", "auto:idle", "auto:hold", "auto:dwell", "manual", "default"])
def test_every_code_gives_nonempty_text_without_the_configured_mode(code):
    r = room(code)
    r["mode"] = "manual"  # the configured mode must never leak into the text of an auto code
    text = reason_text(r, sensors(lum=1000, mov=1))
    assert text
    if code.startswith("auto:"):
        assert text.startswith("Auto:") and "Manual" not in text
