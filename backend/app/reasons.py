"""Spanish text for why a light is on or off (LIVE-03).

Pure functions. The text is built only from the reason code the device reported and the
rules and readings the dashboard already holds, never from the configured mode. The
comparisons reuse the engine's own `cond`, so the words never disagree with the device.
"""
from shared.engine import cond

OP_TEXT = {"<": "<", "<=": "≤", ">": ">", ">=": "≥", "==": "="}
NEG_OP = {"<": "≥", "<=": ">", ">": "≤", ">=": "<", "==": "≠"}


def fmt_num(v, precise=False):
    """'—' for None, an integer for whole numbers, else a decimal comma.

    One decimal for display; `precise=True` keeps every digit (used for form inputs, so a
    value like 12.25 survives a save without being rounded)."""
    if v is None:
        return "—"
    v = float(v)
    if v.is_integer():
        return str(int(v))
    text = repr(v) if precise else "%.1f" % v
    return text.replace(".", ",")


def _engine_cond(rule):
    return {"op": rule["op"], "threshold": rule["threshold"], "hyst": rule.get("hysteresis", 0) or 0}


def _release_value(c):
    h = c["hyst"]
    return c["threshold"] + h if c["op"] in ("<", "<=") else c["threshold"] - h


def cond_text(c, name, value, held):
    """'{name} {value} {op} umbral {threshold}'.

    When `held` is true but the plain comparison fails, the value sits inside the
    hysteresis band: the text names the release value instead of a false-looking claim."""
    name = name.lower()
    t = fmt_num(c["threshold"])
    shown = fmt_num(value)
    op = OP_TEXT[c["op"]]
    if held and value is not None and not cond(c, value, False) and c["op"] != "==":
        return "%s %s %s %s (umbral %s con histéresis %s)" % (
            name,
            shown,
            op,
            fmt_num(_release_value(c)),
            t,
            fmt_num(c["hyst"]),
        )
    return "%s %s %s umbral %s" % (name, shown, op, t)


def _neg_text(c, name, value):
    return "%s %s %s umbral %s" % (name.lower(), fmt_num(value), NEG_OP[c["op"]], fmt_num(c["threshold"]))


def _trigger_text(c, name, value):
    """Why a lone trigger fired: a `<`/`<=` condition is darkness (the twilight sensor), the rest
    reads as that sensor having detected something."""
    if c["op"] in ("<", "<="):
        return "está oscuro (%s)" % cond_text(c, name, value, True)
    return "%s detectado" % name.lower()


def reason_text(room, sensors_by_id):
    code = room.get("light_reason")
    if code is None or room.get("light_on") is None:
        return "Sin datos del dispositivo"
    if code == "manual":
        return "Manual desde la app"
    if code == "default":
        return "Sin regla automática: estado por defecto"

    rules = sorted(room.get("rules", []), key=lambda r: (r.get("position", 0), r.get("id", 0)))
    requires = [r for r in rules if r["role"] == "require"]
    triggers = [r for r in rules if r["role"] == "trigger"]

    def info(rule):
        s = sensors_by_id.get(rule["sensor_id"]) or {}
        return _engine_cond(rule), s.get("name") or "sensor %s" % rule["sensor_id"], s.get("value")

    if code == "auto:trigger":
        parts = []
        for r in requires:
            c, name, v = info(r)
            parts.append(cond_text(c, name, v, True))
        for r in triggers:
            c, name, v = info(r)
            if cond(c, v, True):
                # Any one trigger is enough when nothing is required (night OR movement, DEC-14).
                parts.append(_trigger_text(c, name, v) if not requires else cond_text(c, name, v, True))
                break
        return "Auto: " + " y ".join(parts) if parts else "Auto: condiciones cumplidas"
    if code == "auto:hold":
        return "Auto: encendida %s s tras la última activación" % fmt_num(room.get("hold_s"))
    if code == "auto:idle":
        for r in requires:
            c, name, v = info(r)
            if not cond(c, v, False):
                if v is None:
                    return "Auto: esperando lecturas"
                return "Auto: " + _neg_text(c, name, v)
        if triggers:
            items = []
            for r in triggers:
                c, name, v = info(r)
                items.append(_neg_text(c, name, v))
            return "Auto: ningún disparador activo (" + ", ".join(items) + ")"
        return "Auto: esperando lecturas"
    if code == "auto:dwell":
        return "Auto: esperando el tiempo mínimo entre cambios"
    return "Estado: %s" % code


NIGHT = "Noche"
DAY = "Día"


def day_night(value, rule, prev=None):
    """'Noche' / 'Día' for a sensor that is a `<` condition of a room rule (the twilight sensor).

    Same hysteresis as the engine, by reusing its `cond`: Noche when value < threshold, Día
    when value >= threshold + hysteresis, and inside the band the previous label stays.
    With no previous label (first render) only the threshold decides. None for no reading."""
    if value is None:
        return None
    return NIGHT if cond(_engine_cond(rule), value, prev == NIGHT) else DAY


def in_day_night_band(value, rule):
    """True when value sits inside the hysteresis band, where the previous label must stay."""
    if value is None:
        return False
    c = _engine_cond(rule)
    return cond(c, value, True) != cond(c, value, False)
