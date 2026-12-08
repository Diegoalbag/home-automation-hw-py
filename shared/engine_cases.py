# Engine cases: plain asserts, no pytest import, so the same file runs on the ESP32.
# Generic cases use inline rooms; the default-rule cases derive their inputs from
# sala_config.json so calibrating the numbers never breaks the suite.
try:
    import engine
except ImportError:
    from shared import engine
try:
    import json
except ImportError:
    import ujson as json


def load_sala_config():
    try:
        f = open("sala_config.json")
    except OSError:
        f = open("shared/sala_config.json")
    try:
        return json.loads(f.read())
    finally:
        f.close()


def _approx(a, b):
    return abs(a - b) < 1e-3


def _room(hold_s=25, min_on_s=3, min_off_s=1):
    # Inline room: sensor 1 = light (dark when < 100, released at 120),
    # sensor 3 = a generic '<' trigger (active below 10, released at 14), independent of
    # sala_config.json, sensor 2 = PIR (== 1).
    return {
        "mode": "auto",
        "manual_on": False,
        "default_on": False,
        "auto": {
            "require": [{"sensor_id": 1, "op": "<", "threshold": 100, "hyst": 20}],
            "trigger": [
                {"sensor_id": 3, "op": "<", "threshold": 10, "hyst": 4},
                {"sensor_id": 2, "op": "==", "threshold": 1, "hyst": 0},
            ],
            "hold_s": hold_s,
            "min_on_s": min_on_s,
            "min_off_s": min_off_s,
        },
    }


def _active_inactive(c):
    # (value that activates the condition, value that clears it) derived from the op.
    t = c["threshold"]
    h = c.get("hyst", 0)
    op = c["op"]
    if op == "<" or op == "<=":
        return (t - 1, t + h + 1)
    if op == ">" or op == ">=":
        return (t + 1, t - h - 1)
    return (t, t - 1 if t >= 1 else t + 1)


def _first_cond(auto, op_in):
    # First condition of the room (require, then trigger) whose op is in op_in.
    for c in auto["require"] + auto["trigger"]:
        if c["op"] in op_in:
            return c
    return None


def _cfg_inputs():
    # Night OR movement (DEC-14): the LDR ("<") and the PIR ("==") are both triggers, but the
    # inputs are looked up by op so the cases survive a change of role or of the calibrated numbers.
    room = load_sala_config()["rooms"][0]
    a = room["auto"]
    ldr = _first_cond(a, ("<", "<="))
    pir = _first_cond(a, ("==",))
    active, inactive = _active_inactive(pir)
    return {
        "room": room,
        "dark": ldr["threshold"] - 1,
        "bright": ldr["threshold"] + ldr["hyst"] + 1,
        "band": ldr["threshold"] + 1,  # above the threshold, below threshold + hyst
        "hyst": ldr["hyst"],
        "motion": active,
        "still": inactive,
        "ldr_id": ldr["sensor_id"],
        "pir_id": pir["sensor_id"],
        "hold_ms": a["hold_s"] * 1000,
    }


def _vals(ci, ldr, pir):
    return {ci["ldr_id"]: ldr, ci["pir_id"]: pir}


def test_dark_alone_turns_on_then_hold_then_off():
    ci = _cfg_inputs()
    room = ci["room"]
    st = engine.new_state()
    # Dark with no movement is enough: the light follows the night.
    assert engine.evaluate(room, _vals(ci, ci["dark"], ci["still"]), st, 0) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, _vals(ci, ci["dark"], ci["still"]), st, 60000) == (True, engine.R_TRIGGER)
    # Uncovered (bright): held for hold_s after the last dark sample, then off.
    day = _vals(ci, ci["bright"], ci["still"])
    assert engine.evaluate(room, day, st, 61000) == (True, engine.R_HOLD)
    assert engine.evaluate(room, day, st, 60000 + ci["hold_ms"] - 1) == (True, engine.R_HOLD)
    assert engine.evaluate(room, day, st, 60000 + ci["hold_ms"]) == (False, engine.R_IDLE)


def test_motion_alone_in_bright_turns_on_then_hold_then_off():
    ci = _cfg_inputs()
    room = ci["room"]
    st = engine.new_state()
    assert engine.evaluate(room, _vals(ci, ci["bright"], ci["motion"]), st, 0) == (True, engine.R_TRIGGER)
    away = _vals(ci, ci["bright"], ci["still"])
    assert engine.evaluate(room, away, st, 1000) == (True, engine.R_HOLD)
    assert engine.evaluate(room, away, st, ci["hold_ms"] - 1) == (True, engine.R_HOLD)
    assert engine.evaluate(room, away, st, ci["hold_ms"]) == (False, engine.R_IDLE)


def test_neither_dark_nor_motion_stays_off():
    ci = _cfg_inputs()
    st = engine.new_state()
    away = _vals(ci, ci["bright"], ci["still"])
    for t in (0, 1000, 60000):
        assert engine.evaluate(ci["room"], away, st, t) == (False, engine.R_IDLE)


def test_dark_trigger_hysteresis_band_keeps_the_previous_state():
    ci = _cfg_inputs()
    room = ci["room"]
    if ci["hyst"] < 2:
        return
    band = _vals(ci, ci["band"], ci["still"])
    # From bright, a value inside the band does not count as dark.
    st = engine.new_state()
    assert engine.evaluate(room, _vals(ci, ci["bright"], ci["still"]), st, 0) == (False, engine.R_IDLE)
    assert engine.evaluate(room, band, st, 100) == (False, engine.R_IDLE)
    # From dark, the same value still counts as dark (no flicker around the threshold).
    st = engine.new_state()
    assert engine.evaluate(room, _vals(ci, ci["dark"], ci["still"]), st, 0) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, band, st, 100) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, band, st, 200) == (True, engine.R_TRIGGER)


def test_hysteresis_band_never_toggles():
    room = _room(hold_s=0, min_on_s=0, min_off_s=0)
    # From inactive, values inside [100, 120) never activate the requirement.
    st = engine.new_state()
    t = 0
    for v in (100, 110, 119, 105, 100, 119):
        assert engine.evaluate(room, {1: v, 2: 1, 3: 200}, st, t) == (False, engine.R_IDLE)
        t += 100
    # Once active, values inside the band keep it active.
    assert engine.evaluate(room, {1: 99, 2: 1, 3: 200}, st, t) == (True, engine.R_TRIGGER)
    for v in (100, 110, 119, 105, 100, 119):
        t += 100
        assert engine.evaluate(room, {1: v, 2: 1, 3: 200}, st, t) == (True, engine.R_TRIGGER)
    t += 100
    assert engine.evaluate(room, {1: 120, 2: 1, 3: 200}, st, t) == (False, engine.R_IDLE)


def test_min_on_dwell_blocks_early_off():
    room = _room(hold_s=0, min_on_s=3, min_off_s=1)
    st = engine.new_state()
    assert engine.evaluate(room, {1: 50, 2: 1, 3: 200}, st, 0) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, {1: 200, 2: 1, 3: 200}, st, 1000) == (True, engine.R_DWELL)
    assert engine.evaluate(room, {1: 200, 2: 1, 3: 200}, st, 3000) == (False, engine.R_IDLE)


def test_first_turn_on_not_delayed_by_min_off():
    room = _room(hold_s=0, min_on_s=3, min_off_s=10)
    st = engine.new_state()
    assert st["changed_ms"] is None
    assert engine.evaluate(room, {1: 50, 2: 0, 3: 5}, st, 5) == (True, engine.R_TRIGGER)


def test_stale_none_keeps_state():
    room = _room()
    st = engine.new_state()
    assert engine.evaluate(room, {1: 50, 2: 0, 3: 5}, st, 0) == (True, engine.R_TRIGGER)
    # Every sensor stale: each condition keeps its previous state, so still triggered.
    assert engine.evaluate(room, {1: None, 2: None, 3: None}, st, 1000) == (True, engine.R_TRIGGER)
    c = {"op": "<", "threshold": 100, "hyst": 20}
    assert engine.cond(c, None, True) is True
    assert engine.cond(c, None, False) is False


def test_manual_switches_immediately():
    room = _room()
    room["mode"] = "manual"
    room["manual_on"] = True
    st = engine.new_state()
    assert engine.evaluate(room, {}, st, 0) == (True, engine.R_MANUAL)
    room["manual_on"] = False
    assert engine.evaluate(room, {}, st, 10) == (False, engine.R_MANUAL)
    room["manual_on"] = True
    assert engine.evaluate(room, {}, st, 20) == (True, engine.R_MANUAL)


def test_default_mode_without_auto():
    room = {"mode": "auto", "default_on": True}
    st = engine.new_state()
    assert engine.evaluate(room, {}, st, 0) == (True, engine.R_DEFAULT)
    room = {"mode": "auto", "default_on": False}
    assert engine.evaluate(room, {}, st, 10) == (False, engine.R_DEFAULT)


def test_threshold_boundary_lt():
    c = {"op": "<", "threshold": 100, "hyst": 20}
    assert engine.cond(c, 99, False) is True
    assert engine.cond(c, 100, False) is False
    assert engine.cond(c, 119, True) is True
    assert engine.cond(c, 120, True) is False
    le = {"op": "<=", "threshold": 100, "hyst": 20}
    assert engine.cond(le, 100, False) is True
    assert engine.cond(le, 101, False) is False


def test_threshold_boundary_gt():
    c = {"op": ">", "threshold": 100, "hyst": 20}
    assert engine.cond(c, 101, False) is True
    assert engine.cond(c, 100, False) is False
    assert engine.cond(c, 81, True) is True
    assert engine.cond(c, 80, True) is False
    ge = {"op": ">=", "threshold": 100, "hyst": 20}
    assert engine.cond(ge, 100, False) is True
    assert engine.cond(ge, 99, False) is False
    eq = {"op": "==", "threshold": 1, "hyst": 0}
    assert engine.cond(eq, 1, False) is True
    assert engine.cond(eq, 0, True) is False


def test_hold_and_dwell_boundaries():
    # Hold: still held 1 ms before hold_s*1000, expired exactly at it.
    room = _room(hold_s=25, min_on_s=3, min_off_s=1)
    st = engine.new_state()
    assert engine.evaluate(room, {1: 50, 2: 0, 3: 5}, st, 0) == (True, engine.R_TRIGGER)
    away = {1: 50, 2: 0, 3: 200}
    assert engine.evaluate(room, away, st, 24999) == (True, engine.R_HOLD)
    assert engine.evaluate(room, away, st, 25000) == (False, engine.R_IDLE)
    # Dwell: blocked 1 ms early, allowed exactly at min_on_s / min_off_s.
    room = _room(hold_s=0, min_on_s=3, min_off_s=1)
    st = engine.new_state()
    on_v = {1: 50, 2: 1, 3: 200}
    off_v = {1: 200, 2: 1, 3: 200}
    assert engine.evaluate(room, on_v, st, 0) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, off_v, st, 2999) == (True, engine.R_DWELL)
    assert engine.evaluate(room, off_v, st, 3000) == (False, engine.R_IDLE)
    assert engine.evaluate(room, on_v, st, 3999) == (False, engine.R_DWELL)
    assert engine.evaluate(room, on_v, st, 4000) == (True, engine.R_TRIGGER)


def test_empty_groups_and_single_sample():
    room = _room()
    room["auto"]["trigger"] = []
    st = engine.new_state()
    assert engine.evaluate(room, {1: 50}, st, 0) == (True, engine.R_TRIGGER)
    room = _room()
    room["auto"]["require"] = []
    st = engine.new_state()
    assert engine.evaluate(room, {2: 1, 3: 200}, st, 0) == (True, engine.R_TRIGGER)
    assert engine.Filter(1).push(5.0) == 5.0
    assert engine.Filter(3).push(7) == 7
    assert engine.Filter(3, True).push(7) == 7


def test_order_and_upper_median():
    room = _room()
    room["auto"]["require"] = [
        {"sensor_id": 1, "op": "<", "threshold": 100, "hyst": 20},
        {"sensor_id": 4, "op": ">", "threshold": 5, "hyst": 1},
    ]
    st = engine.new_state()
    # The first require item is false; the second must still be evaluated (no short-circuit).
    engine.evaluate(room, {1: 500, 2: 0, 3: 200, 4: 9}, st, 0)
    keys = sorted(st["c"].keys())
    assert keys == ["q0", "q1", "t0", "t1"], keys
    assert st["c"]["q0"] is False
    assert st["c"]["q1"] is True
    f = engine.Filter(4, True)
    out = None
    for x in (4, 1, 3, 2):
        out = f.push(x)
    assert out == 3


def test_filter_mean_tolerance():
    f = engine.Filter(3)
    f.push(1)
    f.push(2)
    assert _approx(f.push(4), 7.0 / 3.0)
    assert _approx(f.push(10), 16.0 / 3.0)
    assert _approx(engine.Filter(2).push(0.1), 0.1)


def test_sala_config_default_rule():
    ci = _cfg_inputs()
    room = ci["room"]
    a = room["auto"]
    # Night OR movement: nothing required, the LDR and the PIR are the two triggers.
    assert len(a["require"]) == 0 and len(a["trigger"]) == 2
    assert a["hold_s"] > 0 and a["min_on_s"] >= 0 and a["min_off_s"] >= 0
    # Bright with no motion keeps it OFF.
    st = engine.new_state()
    assert engine.evaluate(room, _vals(ci, ci["bright"], ci["still"]), st, 0) == (False, engine.R_IDLE)
    # Motion alone turns it ON, dark alone keeps it ON, both together too.
    assert engine.evaluate(room, _vals(ci, ci["bright"], ci["motion"]), st, 100) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, _vals(ci, ci["dark"], ci["still"]), st, 200) == (True, engine.R_TRIGGER)
    assert engine.evaluate(room, _vals(ci, ci["dark"], ci["motion"]), st, 300) == (True, engine.R_TRIGGER)


def test_reason_code_values():
    assert engine.R_MANUAL == "manual"
    assert engine.R_DEFAULT == "default"
    assert engine.R_TRIGGER == "auto:trigger"
    assert engine.R_HOLD == "auto:hold"
    assert engine.R_IDLE == "auto:idle"
    assert engine.R_DWELL == "auto:dwell"
