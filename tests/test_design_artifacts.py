"""The design artifacts of docs/diseno come from the real code (DOC-02)."""
import importlib.util
import json
import os
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from backend.app.models import Base

ROOT = Path(__file__).resolve().parents[1]
DISENO = ROOT / "docs" / "diseno"
CONFIG = ROOT / "shared" / "sala_config.json"
TOOL = ROOT / "tools" / "design_artifacts.py"

_spec = importlib.util.spec_from_file_location("design_artifacts", TOOL)
da = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(da)


def _config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _rows(config=None):
    return da.pin_rows(config or _config(), da.NODEMCU_LABEL)


def _with_hcsr04():
    """The real config plus a synthetic HC-SR04 sensor (the driver stays supported)."""
    config = _config()
    config["sensors"].append(
        {"id": 4, "room_id": 1, "name": "Distancia", "unit": "cm", "driver": "hcsr04", "pin": 12, "poll_ms": 150,
         "deadband": 1, "params": {"echo_pin": 15, "timeout_us": 12000, "max_cm": 200}}
    )
    return config


def _with_pins(**pins):
    """The real config with chosen pins: ldr, pir, obst, trig, echo, light (None keeps the null).

    digital without params.invert = PIR; digital with params.invert true = IR obstacle module."""
    config = _config()
    for s in config["sensors"]:
        if s["driver"] == "adc":
            s["pin"] = pins.get("ldr")
        elif s["driver"] == "digital" and s.get("params", {}).get("invert"):
            s["pin"] = pins.get("obst")
        elif s["driver"] == "digital":
            s["pin"] = pins.get("pir")
        elif s["driver"] == "hcsr04":
            s["pin"] = pins.get("trig")
            s["params"]["echo_pin"] = pins.get("echo")
    config["rooms"][0]["light"]["pin"] = pins.get("light")
    return config


# ------------------------------------------------------------------ ER diagram

def test_er_has_every_table_and_column():
    text = da.er_mermaid(Base.metadata)
    assert text.splitlines()[1] == "erDiagram"
    relations = 0
    for table in Base.metadata.tables.values():
        assert "    %s {\n" % table.name in text
        block = text.split("    %s {\n" % table.name, 1)[1].split("    }\n", 1)[0]
        assert len(block.splitlines()) == len(table.columns), table.name
        for column in table.columns:
            line = [l for l in block.splitlines() if l.split()[1] == column.name]
            assert len(line) == 1, (table.name, column.name)
            assert (" PK" in line[0]) == column.primary_key
            assert (" FK" in line[0]) == bool(column.foreign_keys)
            for fk in column.foreign_keys:
                relations += 1
                link = "|o--o{" if column.nullable else "||--o{"
                assert '    %s %s %s : "%s"\n' % (fk.column.table.name, link, table.name, column.name) in text
    assert relations == sum(1 for l in text.splitlines() if ' : "' in l) and relations >= 8
    assert text.count("source") >= 3  # the origin column of readings, events and alerts


def test_committed_er_matches_the_models():
    assert (DISENO / "er.mmd").read_text(encoding="utf-8") == da.er_mermaid(Base.metadata)


def test_entities_are_sorted_by_table_name_and_columns_keep_model_order():
    text = da.er_mermaid(Base.metadata)
    names = [l.split()[0] for l in text.splitlines() if l.endswith(" {")]
    assert names == sorted(Base.metadata.tables) and len(names) == 9
    block = text.split("    sensors {\n", 1)[1].split("    }\n", 1)[0]
    assert [l.split()[1] for l in block.splitlines()] == [c.name for c in Base.metadata.tables["sensors"].columns]


# ------------------------------------------------------------------ pins

def test_pin_rows_cover_every_sensor_and_light_with_no_empty_cell():
    rows = _rows()
    assert [r["signal"] for r in rows] == ["Luminosidad", "Movimiento", "Obstáculo", "Luz Sala"]
    for r in rows:
        for key in ("signal", "component", "board", "gpio", "status"):
            assert str(r[key]).strip(), (r["signal"], key)


def test_null_pins_show_the_proposal_and_set_pins_show_confirmed():
    rows = {r["signal"]: r for r in _rows(_with_pins())}  # all pins null: the proposal, independent of the real config
    assert all(r["status"] == "propuesto, pendiente de chip-id (plan 01-05)" for r in rows.values())
    assert rows["Luminosidad"]["gpio"] == "A0 (canal ADC 0)" and rows["Luminosidad"]["board"] == "A0"
    assert (rows["Movimiento"]["gpio"], rows["Movimiento"]["board"]) == ("GPIO 13", "D7")
    assert (rows["Obstáculo"]["gpio"], rows["Obstáculo"]["board"]) == ("GPIO 14", "D5")
    assert rows["Obstáculo"]["component"] == "Módulo IR de obstáculos (LM393)"
    assert (rows["Luz Sala"]["gpio"], rows["Luz Sala"]["board"]) == ("GPIO 5", "D1")
    chosen = {r["signal"]: r for r in _rows(_with_pins(ldr=0, pir=4, obst=12, light=16))}
    assert all(r["status"] == "confirmado (shared/sala_config.json)" for r in chosen.values())
    assert chosen["Movimiento"]["gpio"] == "GPIO 4" and chosen["Movimiento"]["board"] == "D2"
    one_null = {r["signal"]: r for r in _rows(_with_pins(ldr=0, pir=4, obst=None, light=16))}
    assert one_null["Obstáculo"]["status"].startswith("propuesto") and one_null["Movimiento"]["status"].startswith("confirmado")


def test_two_signals_on_one_gpio_exit_1_naming_both(tmp_path, capsys):
    bad = _with_pins(pir=13, light=13)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(bad), encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as stop:
        da.main(["--config", str(cfg), "--out", str(out)])
    assert stop.value.code == 1
    err = capsys.readouterr().err
    assert "El GPIO 13 está asignado a Movimiento y a Luz Sala" in err
    assert not out.exists() or not list(out.iterdir())  # nothing was written
    with pytest.raises(da.PinConflict, match="El GPIO 13 está asignado a Movimiento y a Obstáculo"):
        da.pin_rows(_with_pins(pir=13, obst=13, light=5), da.NODEMCU_LABEL)


def test_the_adc_channel_is_listed_apart_and_never_collides_with_gpio_0():
    rows = _rows(_with_pins(ldr=0, pir=0, obst=14, light=5))
    by = {r["signal"]: r for r in rows}
    assert by["Luminosidad"]["gpio"] == "A0 (canal ADC 0)" and by["Luminosidad"]["gpio_number"] is None
    assert by["Movimiento"]["gpio"] == "GPIO 0"


def test_rows_are_ordered_by_sensor_id_then_room_id():
    config = _config()
    config["sensors"].reverse()
    config["rooms"].append({"id": 2, "name": "Cocina", "light": {"pin": 4, "active_high": True}})
    config["rooms"].reverse()
    assert [r["signal"] for r in _rows(config)] == [
        "Luminosidad", "Movimiento", "Obstáculo", "Luz Sala", "Luz Cocina",
    ]


def test_labels_come_from_pins_py_read_with_ast_and_never_imported(tmp_path):
    pins = tmp_path / "pins.py"
    pins.write_text('raise SystemExit("imported")\nDLABEL = {13: "Q7", 5: "Q1"}\n', encoding="utf-8")
    assert da.load_labels(pins) == {13: "Q7", 5: "Q1"}
    assert da.load_labels(tmp_path / "missing.py") == da.NODEMCU_LABEL
    pins.write_text("DLABEL = dict(x=1)\n", encoding="utf-8")
    assert da.load_labels(pins) == da.NODEMCU_LABEL
    labelled = {r["signal"]: r for r in da.pin_rows(_config(), {13: "Q7", 5: "Q1"})}
    assert labelled["Movimiento"]["board"] == "Q7"


def test_the_connection_diagram_has_the_rails_and_the_ir_module_on_3v3():
    text = da.connections_mermaid(_rows())
    assert "flowchart LR" in text and 'r3v3["3V3"]' in text and 'rvin["VIN 5 V"]' in text and 'rgnd["GND"]' in text
    assert "Transistor" in text and "divisor 1 kΩ" not in text
    lines = text.splitlines()
    ir_node = next(l.split("[")[0].strip() for l in lines if "Módulo IR de obstáculos" in l)
    assert "    r3v3 --- %s" % ir_node in lines and "    rvin --- %s" % ir_node not in lines
    assert any("GPIO 14" in l and ir_node in l for l in lines)
    for r in _rows():
        assert r["gpio"] in text.replace("A0 (canal ADC 0)", r["gpio"]) or r["gpio"] in text


def test_an_hcsr04_sensor_still_gets_trig_echo_rows_and_the_divider_note():
    rows = da.pin_rows(_with_hcsr04(), da.NODEMCU_LABEL)
    assert [r["signal"] for r in rows] == [
        "Luminosidad", "Movimiento", "Obstáculo", "Distancia (TRIG)", "Distancia (ECHO)", "Luz Sala",
    ]
    text = da.connections_mermaid(rows)
    assert "divisor 1 kΩ / 2 kΩ" in text


def test_the_pin_table_has_the_spanish_columns():
    text = da.pins_markdown(_rows())
    assert "| Señal | Componente | Pin de la placa | GPIO o canal | Estado |" in text
    assert text.count("\n| ") == 5  # header plus four rows


def test_floor_plan_is_xml_with_every_sensor_and_the_room():
    root = ET.fromstring(da.floor_plan_svg(_config()).encode("utf-8"))
    texts = " ".join("".join(el.itertext()) for el in root.iter())
    for name in ("Luminosidad", "Movimiento", "Obstáculo", "Sala", "frente abierto", "sin escala"):
        assert name in texts
    assert root.tag.endswith("svg")
    hostile = _config()
    hostile["sensors"][0]["name"] = "<b>&"
    ET.fromstring(da.floor_plan_svg(hostile).encode("utf-8"))  # escaped, still well-formed


# ------------------------------------------------------------------ reruns and parallel runs

def _snapshot(directory):
    return {p.name: p.read_bytes() for p in sorted(Path(directory).iterdir())}


def test_two_runs_are_byte_identical(tmp_path):
    da.generate(tmp_path, CONFIG)
    first = _snapshot(tmp_path)
    da.generate(tmp_path, CONFIG)
    assert _snapshot(tmp_path) == first
    assert sorted(first) == sorted(da.FILES)
    assert first["er.mmd"] == (DISENO / "er.mmd").read_bytes()


def test_the_committed_generated_files_are_current(tmp_path):
    da.generate(tmp_path, CONFIG)
    for name in da.FILES:
        assert (DISENO / name).read_bytes() == (tmp_path / name).read_bytes(), name


def test_parallel_runs_leave_complete_identical_files(tmp_path):
    serial = tmp_path / "serial"
    shared = tmp_path / "shared"
    da.generate(serial, CONFIG)
    errors = []
    go = threading.Barrier(4)

    def run():
        try:
            go.wait(timeout=10)
            for _ in range(5):
                da.generate(shared, CONFIG)
        except Exception as exc:  # noqa: BLE001 - reported below
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors, errors
    assert _snapshot(shared) == _snapshot(serial)
    assert not [p for p in shared.iterdir() if p.name.endswith(".tmp")]


def test_an_interrupted_write_leaves_no_partial_file_and_no_temporary(tmp_path, monkeypatch):
    target = tmp_path / "pines.md"
    da.write_atomic(target, "completo\n")

    def boom(src, dst):
        raise OSError("interrumpido")

    monkeypatch.setattr(da.os, "replace", boom)
    with pytest.raises(OSError):
        da.write_atomic(target, "a medias\n")
    assert target.read_text(encoding="utf-8") == "completo\n"
    assert [p.name for p in tmp_path.iterdir()] == ["pines.md"]


# ------------------------------------------------------------------ privacy

def test_generated_docs_hold_no_secrets(tmp_path):
    da.generate(tmp_path, CONFIG)
    secrets = ["postgresql+psycopg://"]
    for var in ("DATABASE_URL", "TEST_DATABASE_URL"):
        url = os.environ.get(var)
        if url:
            password = make_url(url).password
            if password:
                secrets.append(password)
    token = os.environ.get("DEVICE_TOKEN")
    if token:
        secrets.append(token)
    checked = 0
    for folder in (DISENO, tmp_path):
        for path in sorted(folder.iterdir()):
            if path.suffix not in (".mmd", ".md", ".svg"):
                continue
            text = path.read_text(encoding="utf-8")
            checked += 1
            for secret in secrets:
                assert secret not in text, path.name
    assert checked == 11  # seven committed text files and four fresh ones
    source = TOOL.read_text(encoding="utf-8")
    assert "dotenv" not in source and "os.environ" not in source and "getenv" not in source


# ------------------------------------------------------------------ hand-written files

def test_the_flow_names_real_things():
    flow = (DISENO / "flujo.mmd").read_text(encoding="utf-8")
    code = {
        "/api/device/sync": ROOT / "backend/app/main.py",
        "/api/stream": ROOT / "backend/app/web.py",
        "config_version": ROOT / "backend/app/control.py",
        "record_sync": ROOT / "backend/app/control.py",
        "shared/engine.py": ROOT / "shared/engine.py",
        "firmware/app.py": ROOT / "firmware/app.py",
        "firmware/cfgstore.py": ROOT / "firmware/cfgstore.py",
        "alerts.watchdog": ROOT / "backend/app/alerts.py",
    }
    for needle, path in code.items():
        assert needle in flow, needle
        assert path.exists(), path
        if path.suffix == ".py" and needle not in ("shared/engine.py", "firmware/app.py", "firmware/cfgstore.py"):
            assert needle.split(".")[-1] in path.read_text(encoding="utf-8"), needle
    assert flow.lstrip().startswith("%%") and "flowchart" in flow


def test_the_readme_names_every_artifact_and_every_screen_capture():
    readme = (DISENO / "README.md").read_text(encoding="utf-8")
    for path in sorted(DISENO.iterdir()):
        if path.suffix in (".mmd", ".md", ".svg") and path.name != "README.md":
            assert path.name in readme, path.name
    for name in (
        "03-panel.png",
        "03-sensores.png",
        "03-historial.png",
        "03-graficas.png",
        "03-reporte.pdf",
        "03-alerta-abierta.png",
        "docs/evidence/maqueta/",
        "uv run python tools/design_artifacts.py",
        "Paso humano opcional",
    ):
        assert name in readme, name


def test_the_component_list_marks_what_only_the_builder_knows():
    text = (DISENO / "componentes.md").read_text(encoding="utf-8")
    assert "| Componente | Cantidad | Función | Conexión | Notas |" in text
    assert "[[PENDIENTE: valor usado en la maqueta]]" in text
    for part in ("ESP8266MOD", "LDR", "HC-SR501", "LM393", "1 kΩ", "100 kΩ", "PostgreSQL 18", "hotspot"):
        assert part in text, part
