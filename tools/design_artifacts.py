"""Generate the design artifacts of docs/diseno from the real code (DOC-02).

    uv run python tools/design_artifacts.py [--out DIR] [--config PATH]

Writes er.mmd (from backend/app/models.py), pines.md, conexiones.mmd and planta-sala.svg (from
shared/sala_config.json, with the board labels of firmware/pins.py when that file exists). The
output has no dates, so a rerun is byte-identical. The tool never loads the env file and never
prints environment values: nothing secret can reach docs/diseno (D-13).
"""
import argparse
import ast
import json
import os
import sys
import threading
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import Boolean, DateTime, Float, Integer, Text  # noqa: E402

from backend.app.models import Base  # noqa: E402

DEFAULT_OUT = ROOT / "docs" / "diseno"
DEFAULT_CONFIG = ROOT / "shared" / "sala_config.json"
PINS_PATH = ROOT / "firmware" / "pins.py"

# NodeMCU (ESP8266) silkscreen label by GPIO number.
NODEMCU_LABEL = {16: "D0", 5: "D1", 4: "D2", 0: "D3", 2: "D4", 14: "D5", 12: "D6", 13: "D7", 15: "D8", 1: "TX", 3: "RX"}

# The proposed pin map of .planning/phases/01-print-started-and-hotspot-proven/01-RESEARCH.md
# section 3, used until the pins are written to shared/sala_config.json (plan 01-05):
# LDR on A0 (ADC channel 0), PIR on GPIO13, Sala light GPIO5. The IR obstacle module sits on GPIO14
# (D5) per DEC-11; the HC-SR04 proposal (TRIG GPIO12, ECHO GPIO14) is kept for configs that still use it.
PROPOSED = {
    "adc": {"pin": 0},
    "digital": {"pin": 13},
    "ir": {"pin": 14},
    "hcsr04": {"pin": 12, "echo_pin": 14},
    "light": {"pin": 5},
}

PROPOSED_TEXT = "propuesto, pendiente de chip-id (plan 01-05)"
CONFIRMED_TEXT = "confirmado (shared/sala_config.json)"

COMPONENT = {
    "adc": "LDR (fotorresistencia) con divisor de tensión",
    "digital": "PIR HC-SR501",
    "ir": "Módulo IR de obstáculos (LM393)",
    "hcsr04": "HC-SR04 (ultrasónico)",
    "light": "LED de la habitación con transistor",
}

FILES = ("er.mmd", "pines.md", "conexiones.mmd", "planta-sala.svg")


class PinConflict(ValueError):
    """Two signals were given the same GPIO."""


def load_labels(pins_path=PINS_PATH):
    """The board labels from the DLABEL dict literal of firmware/pins.py, read with ast and never
    imported; NODEMCU_LABEL when the file or the literal is missing."""
    try:
        tree = ast.parse(Path(pins_path).read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError):
        return dict(NODEMCU_LABEL)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DLABEL" for t in node.targets):
            try:
                labels = ast.literal_eval(node.value)
            except ValueError:
                break
            if isinstance(labels, dict) and labels:
                return {int(k): str(v) for k, v in labels.items()}
    return dict(NODEMCU_LABEL)


def _pin_cell(driver, number, labels):
    if driver == "adc":
        return "A0", "A0 (canal ADC %d)" % number
    return labels.get(number, "—"), "GPIO %d" % number


def sensor_kind(sensor):
    """"ir" for a digital sensor whose params.invert is true (the IR obstacle module), else its driver name."""
    if sensor["driver"] == "digital" and (sensor.get("params") or {}).get("invert"):
        return "ir"
    return sensor["driver"]


def _row(signal, component, driver, configured, proposed, labels, group, kind=None):
    number = proposed if configured is None else configured
    board, gpio = _pin_cell(driver, number, labels)
    return {
        "signal": signal,
        "component": component,
        "board": board,
        "gpio": gpio,
        "status": PROPOSED_TEXT if configured is None else CONFIRMED_TEXT,
        "gpio_number": None if driver == "adc" else number,
        "group": group,
        "driver": driver,
        "kind": kind or driver,
    }


def pin_rows(config, labels):
    """One row per signal: the sensors by id (the HC-SR04 gives TRIG and ECHO), then one per room light by room id.

    A null pin shows the proposed GPIO and says it is pending; a GPIO used by two signals raises PinConflict.
    The ADC channel is a different namespace and never collides with a GPIO."""
    rows = []
    for s in sorted(config["sensors"], key=lambda s: s["id"]):
        driver = s["driver"]
        kind = sensor_kind(s)
        proposed = PROPOSED.get(kind, {})
        name, group = s["name"], "sensor-%d" % s["id"]
        component = COMPONENT.get(kind, driver)
        if driver == "hcsr04":
            echo = (s.get("params") or {}).get("echo_pin")
            rows.append(_row("%s (TRIG)" % name, component, driver, s.get("pin"), proposed.get("pin", 12), labels, group))
            rows.append(_row("%s (ECHO)" % name, component, driver, echo, proposed.get("echo_pin", 14), labels, group))
        else:
            rows.append(_row(name, component, driver, s.get("pin"), proposed.get("pin", 0), labels, group, kind))
    for r in sorted(config["rooms"], key=lambda r: r["id"]):
        light = r.get("light") or {}
        rows.append(
            _row("Luz %s" % r["name"], COMPONENT["light"], "light", light.get("pin"), PROPOSED["light"]["pin"], labels, "room-%d" % r["id"])
        )
    seen = {}
    for row in rows:
        n = row["gpio_number"]
        if n is None:
            continue
        if n in seen:
            raise PinConflict("El GPIO %d está asignado a %s y a %s" % (n, seen[n], row["signal"]))
        seen[n] = row["signal"]
    return rows


# ------------------------------------------------------------------ ER diagram

def _type_name(column):
    t = column.type
    if isinstance(t, Boolean):
        return "bool"
    if isinstance(t, Integer):
        return "int"
    if isinstance(t, Float):
        return "float"
    if isinstance(t, DateTime):
        return "timestamptz" if t.timezone else "timestamp"
    if isinstance(t, Text):
        return "text"
    return "text"


def er_mermaid(metadata):
    """The Mermaid erDiagram of every table: entities by table name, columns in model order, one
    relationship line per foreign key ('|o--o{' when the column is nullable)."""
    lines = ["%% Generado por tools/design_artifacts.py desde backend/app/models.py (Base.metadata). No editar a mano.", "erDiagram"]
    relations = []
    for table in sorted(metadata.tables.values(), key=lambda t: t.name):
        lines.append("    %s {" % table.name)
        for column in table.columns:
            marks = []
            if column.primary_key:
                marks.append("PK")
            if column.foreign_keys:
                marks.append("FK")
                for fk in column.foreign_keys:
                    link = "|o--o{" if column.nullable else "||--o{"
                    relations.append((fk.column.table.name, table.name, column.name, link))
            lines.append("        %s %s%s" % (_type_name(column), column.name, (" " + ", ".join(marks)) if marks else ""))
        lines.append("    }")
    for parent, child, column, link in sorted(relations):
        lines.append('    %s %s %s : "%s"' % (parent, link, child, column))
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ pin table and connections

def pins_markdown(rows):
    out = [
        "# Pines de la maqueta",
        "",
        "Tabla generada por `tools/design_artifacts.py` desde `shared/sala_config.json`. No editar a mano.",
        "",
        "| Señal | Componente | Pin de la placa | GPIO o canal | Estado |",
        "|-------|------------|-----------------|--------------|--------|",
    ]
    for r in rows:
        out.append("| %s | %s | %s | %s | %s |" % (r["signal"], r["component"], r["board"], r["gpio"], r["status"]))
    out += [
        "",
        "El canal analógico (A0) es un pin aparte de los GPIO: no compite con ellos.",
        "",
        "Cuando el plan 01-05 escriba los pines definitivos en `shared/sala_config.json` y `firmware/pins.py`, "
        "vuelve a generar esta tabla con `uv run python tools/design_artifacts.py`.",
    ]
    return "\n".join(out) + "\n"


def _q(text):
    return text.replace('"', "'")


def connections_mermaid(rows):
    """A Mermaid flowchart: the board, one node per component, one labelled edge per signal and the power rails."""
    lines = [
        "%% Generado por tools/design_artifacts.py desde shared/sala_config.json. No editar a mano.",
        "flowchart LR",
        '    placa["ESP8266 NodeMCU"]',
        '    r3v3["3V3"]',
        '    rvin["VIN 5 V"]',
        '    rgnd["GND"]',
    ]
    nodes = {}
    for r in rows:
        if r["group"] in nodes:
            continue
        nodes[r["group"]] = "c%d" % (len(nodes) + 1)
        node = nodes[r["group"]]
        if r["driver"] == "light":
            lines.append('    %s["%s"]' % (node, _q(r["signal"].replace("Luz ", "LED de "))))
            lines.append('    %st["Transistor NPN o MOSFET: 1 kΩ a la base y 100 kΩ a GND"]' % node)
        else:
            name = r["signal"].rsplit(" (", 1)[0] if r["driver"] == "hcsr04" else r["signal"]
            lines.append('    %s["%s: %s"]' % (node, _q(name), _q(r["component"])))
    for r in rows:
        node = nodes[r["group"]]
        pin = "%s, %s" % (r["board"], r["gpio"]) if r["driver"] != "adc" else r["gpio"]
        if r["driver"] == "light":
            lines.append('    placa -- "%s" --> %st --> %s' % (_q(pin), node, node))
        elif r["signal"].endswith("(ECHO)"):
            lines.append('    %s -- "ECHO a %s (divisor 1 kΩ / 2 kΩ)" --> placa' % (node, _q(pin)))
        elif r["signal"].endswith("(TRIG)"):
            lines.append('    placa -- "TRIG a %s" --> %s' % (_q(pin), node))
        else:
            lines.append('    %s -- "%s" --> placa' % (node, _q(pin)))
    for r in rows:
        node = nodes[r["group"]]
        if r["signal"].endswith("(ECHO)"):
            continue
        if r["driver"] == "adc" or r["kind"] == "ir":
            lines.append("    r3v3 --- %s" % node)
        else:
            lines.append("    rvin --- %s" % node)
        lines.append("    %s --- rgnd" % node)
    lines.append("    placa --- rgnd")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ floor plan

def floor_plan_svg(config):
    """A 640x420 sketch of the rooms with a marker per sensor and per light. Not to scale."""
    rooms = sorted(config["rooms"], key=lambda r: r["id"])
    sensors = sorted(config["sensors"], key=lambda s: s["id"])
    gap, left, width = 20, 20, 600
    room_w = (width - gap * (len(rooms) - 1)) / max(1, len(rooms))
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420" role="img" aria-labelledby="t">',
        "  <title id=\"t\">Croquis de planta de la maqueta</title>",
        '  <rect x="0" y="0" width="640" height="420" fill="#ffffff"/>',
        '  <g font-family="sans-serif" font-size="13" fill="#1c2530">',
    ]
    known = set()
    for i, room in enumerate(rooms):
        x0 = left + i * (room_w + gap)
        known.add(room["id"])
        parts.append('    <rect x="%.0f" y="50" width="%.0f" height="300" fill="#f4f6f8" stroke="#1c2530" stroke-width="3"/>' % (x0, room_w))
        parts.append(
            '    <line x1="%.0f" y1="350" x2="%.0f" y2="350" stroke="#f4f6f8" stroke-width="5"/>' % (x0 + 2, x0 + room_w - 2)
        )
        parts.append(
            '    <line x1="%.0f" y1="350" x2="%.0f" y2="350" stroke="#1c2530" stroke-width="2" stroke-dasharray="8 6"/>' % (x0, x0 + room_w)
        )
        parts.append('    <text x="%.0f" y="40" text-anchor="middle" font-weight="bold">%s (frente abierto)</text>' % (x0 + room_w / 2, escape(room["name"])))
        mine = [s for s in sensors if s.get("room_id") == room["id"]]
        for k, s in enumerate(mine):
            x = x0 + (k + 1) * room_w / (len(mine) + 1)
            parts.append('    <circle cx="%.0f" cy="95" r="12" fill="#1b6ec2"/>' % x)
            parts.append('    <text x="%.0f" y="125" text-anchor="middle">%s</text>' % (x, escape(s["name"])))
        parts.append('    <circle cx="%.0f" cy="215" r="14" fill="#f2c200" stroke="#1c2530" stroke-width="2"/>' % (x0 + room_w / 2))
        parts.append('    <text x="%.0f" y="248" text-anchor="middle">Luz de %s</text>' % (x0 + room_w / 2, escape(room["name"])))
    loose = [s for s in sensors if s.get("room_id") not in known]
    for k, s in enumerate(loose):
        x = left + (k + 1) * width / (len(loose) + 1)
        parts.append('    <circle cx="%.0f" cy="375" r="8" fill="#4a5663"/>' % x)
        parts.append('    <text x="%.0f" y="397" text-anchor="middle">%s (sin habitación)</text>' % (x, escape(s["name"])))
    parts.append('    <text x="320" y="412" text-anchor="middle" font-size="11" fill="#4a5663">Croquis sin escala; ubicaciones a confirmar con las fotos de la maqueta</text>')
    parts += ["  </g>", "</svg>"]
    return "\n".join(parts) + "\n"


# ------------------------------------------------------------------ writing

def write_atomic(path, text):
    """Write `text` as UTF-8 to a temporary name unique to this process and thread, then move it into place."""
    path = Path(path)
    tmp = path.with_name("%s.%d.%d.tmp" % (path.name, os.getpid(), threading.get_ident()))
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def generate(out_dir=DEFAULT_OUT, config_path=DEFAULT_CONFIG, pins_path=PINS_PATH):
    """Build all four artifacts (raising PinConflict before any file is touched), then write them. Returns the paths."""
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    rows = pin_rows(config, load_labels(pins_path))
    contents = {
        "er.mmd": er_mermaid(Base.metadata),
        "pines.md": pins_markdown(rows),
        "conexiones.mmd": connections_mermaid(rows),
        "planta-sala.svg": floor_plan_svg(config),
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    return [write_atomic(out / name, contents[name]) for name in FILES]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/design_artifacts.py")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="carpeta de salida (por defecto docs/diseno)")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="documento de configuración (por defecto shared/sala_config.json)")
    args = parser.parse_args(argv)
    try:
        paths = generate(args.out, args.config)
    except PinConflict as e:
        print(str(e), file=sys.stderr)
        raise SystemExit(1) from None
    print("Artefactos generados: " + ", ".join(p.name for p in paths))


if __name__ == "__main__":
    main()
