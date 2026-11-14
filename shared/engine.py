# portable: runs on MicroPython 1.29 and CPython 3.14
# Rule engine for one room. Time arrives as now_ms (monotonic, non-wrapping int).
# Rule shape (D-10): all of require AND any of trigger, held for hold_s,
# plus min_on_s / min_off_s dwell (D-11). Reasons are codes, not texts.
R_MANUAL = "manual"
R_DEFAULT = "default"
R_TRIGGER = "auto:trigger"
R_HOLD = "auto:hold"
R_IDLE = "auto:idle"
R_DWELL = "auto:dwell"


def new_state():
    # Start OFF with NO dwell clock: otherwise the first turn-on waits min_off_s after boot.
    return {"on": False, "changed_ms": None, "last_trig_ms": None, "c": {}}


def cond(c, v, prev):
    """One condition with hysteresis. v is None (stale sensor): keep prev."""
    if v is None:
        return prev
    op = c["op"]
    t = c["threshold"]
    h = c.get("hyst", 0)
    if op == "<":
        return v < (t + h if prev else t)
    if op == "<=":
        return v <= (t + h if prev else t)
    if op == ">":
        return v > (t - h if prev else t)
    if op == ">=":
        return v >= (t - h if prev else t)
    if op == "==":
        return v == t
    raise ValueError("op")


def _eval_group(items, values, cs, prefix):
    """Update memory for EVERY item (no short-circuit). Returns (all_true, any_true)."""
    all_t = True
    any_t = False
    i = 0
    for c in items:
        k = prefix + str(i)
        a = cond(c, values.get(c["sensor_id"]), cs.get(k, False))
        cs[k] = a
        all_t = all_t and a
        any_t = any_t or a
        i += 1
    return all_t, any_t


def _commit(st, on, now_ms):
    if st["on"] != on:
        st["on"] = on
        st["changed_ms"] = now_ms


def evaluate(room, values, st, now_ms):
    """Return (on, reason). Mutates st."""
    if room.get("mode") == "manual":
        on = bool(room.get("manual_on"))
        _commit(st, on, now_ms)  # manual bypasses dwell (user action)
        return on, R_MANUAL
    auto = room.get("auto")
    if not auto:
        on = bool(room.get("default_on"))
        _commit(st, on, now_ms)
        return on, R_DEFAULT
    cs = st["c"]
    req_ok, _ = _eval_group(auto.get("require", ()), values, cs, "q")
    trig = auto.get("trigger", ())
    _, hit = _eval_group(trig, values, cs, "t")
    if not trig:
        hit = True  # no triggers: presence is not required
    if req_ok and hit:
        st["last_trig_ms"] = now_ms  # refresh hold only while require holds
    lt = st["last_trig_ms"]
    held = req_ok and lt is not None and (now_ms - lt) < auto.get("hold_s", 0) * 1000
    if req_ok and hit:
        want, reason = True, R_TRIGGER
    elif held:
        want, reason = True, R_HOLD
    else:
        want, reason = False, R_IDLE
    cur = st["on"]
    if want != cur and st["changed_ms"] is not None:
        need = auto.get("min_on_s" if cur else "min_off_s", 0) * 1000
        if now_ms - st["changed_ms"] < need:
            want, reason = cur, R_DWELL
    _commit(st, want, now_ms)
    return want, reason


class Filter:
    """Moving average (median=False) or upper median of the last n samples."""

    def __init__(self, n=1, median=False):
        self.n = n
        self.median = median
        self.buf = []

    def push(self, x):
        b = self.buf
        b.append(x)
        if len(b) > self.n:
            b.pop(0)
        if self.median:
            s = sorted(b)
            return s[len(s) // 2]
        return sum(b) / len(b)
