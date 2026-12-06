"""Sensor editor (CTRL-04) and global parameters (CTRL-05).

The last test of the module runs a real server and the real simulator process, so it stays at the end.
"""
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app import control
from backend.app.db import make_engine
from backend.app.models import Alert, Device, Event, Room, Rule, Sensor
from tests.conftest import TEST_TOKEN
from tests.test_dashboard import _post, _register

ROOT = Path(__file__).resolve().parents[1]
SIMULATOR = ROOT / "tools" / "simulator.py"

SYNC_S = 1.0
HARNESS_SLACK_S = 1.5

DISTANCIA = {"name": "Distancia", "room_id": "1", "unit": "cm", "enabled": "1", "valid_min": "0", "valid_max": "200"}


def _form(**over):
    data = dict(DISTANCIA)
    data.update(over)
    return {k: v for k, v in data.items() if v is not None}


def _save(client, sensor_id=3, **over):
    return client.post("/sensores/%d" % sensor_id, data=_form(**over))


def _sensor(session, sensor_id=3):
    session.rollback()
    session.expire_all()
    return session.get(Sensor, sensor_id)


def _version(session):
    session.rollback()
    return control.get_config_version(session)


def _count(session, model, **where):
    session.rollback()
    stmt = select(func.count()).select_from(model)
    for key, value in where.items():
        stmt = stmt.where(getattr(model, key) == value)
    return session.scalar(stmt)


def _config_events(session):
    session.rollback()
    return list(session.scalars(select(Event).where(Event.type == "config").order_by(Event.id)))


def _active(session, type, sensor_id=3):
    session.rollback()
    return list(
        session.scalars(
            select(Alert).where(Alert.type == type, Alert.sensor_id == sensor_id, Alert.status.in_(("open", "acknowledged")))
        )
    )


def _set_value(session, value, sensor_id=3):
    session.rollback()
    session.get(Sensor, sensor_id).last_value = value
    session.commit()


def _add_room(session, name="Cocina"):
    session.rollback()
    room = Room(name=name, device_id=1)
    session.add(room)
    session.commit()
    return room.id


def _free_sensor(session, sensor_id=3):
    """Detach the sensor from every rule so it can move to another room."""
    session.rollback()
    for rule in session.scalars(select(Rule).where(Rule.sensor_id == sensor_id)):
        session.delete(rule)
    session.commit()


def _error(response):
    text = response.text
    start = text.index('class="error"')
    return text[text.index(">", start) + 1 : text.index("</p>", start)]


# ------------------------------------------------------------------ tracer behaviors

def test_valid_save_redirects_and_the_range_drives_the_out_of_range_alert(logged_client, db_session):
    _set_value(db_session, 200)
    r = _save(logged_client, valid_min="0", valid_max="100")
    assert r.status_code == 303 and r.headers["location"] == "/sensores?ok=3"
    alerts = _active(db_session, "out_of_range")
    assert len(alerts) == 1 and "fuera de rango" in alerts[0].message
    assert _save(logged_client, valid_max="250").status_code == 303
    assert _active(db_session, "out_of_range") == []


def test_a_rename_bumps_the_version_and_reaches_the_device_document(logged_client, db_session):
    before = _version(db_session)
    assert _save(logged_client, name="Distancia frontal").status_code == 303
    assert _version(db_session) == before + 1
    body = {"device_id": "casa-sala", "config_version": before}
    r = logged_client.post("/api/device/sync", json=body, headers={"X-Device-Token": TEST_TOKEN})
    assert r.status_code == 200
    assert r.json()["config_version"] == before + 1
    names = {s["id"]: s["name"] for s in r.json()["config"]["sensors"]}
    assert names[3] == "Distancia frontal"
    events = _config_events(db_session)
    assert len(events) == 1 and events[0].sensor_id == 3 and events[0].user_id is not None
    assert '"what": "sensor"' in events[0].payload_json


def test_only_enabled_or_bounds_leave_the_version_unchanged_but_add_an_event(logged_client, db_session):
    before = _version(db_session)
    assert _save(logged_client, valid_max="150").status_code == 303
    assert _save(logged_client, enabled=None).status_code == 303
    assert _version(db_session) == before
    assert len(_config_events(db_session)) == 2


@pytest.mark.parametrize(
    "name, ok",
    [("n" * 40, True), ("n" * 41, False)],
)
def test_name_length_boundary(logged_client, db_session, name, ok):
    r = _save(logged_client, name=name)
    if ok:
        assert r.status_code == 303 and _sensor(db_session).name == name
    else:
        assert r.status_code == 400 and _error(r) == "El nombre no puede tener más de 40 caracteres"
        assert _sensor(db_session).name == "Distancia"


@pytest.mark.parametrize("unit, ok", [("u" * 12, True), ("u" * 13, False)])
def test_unit_length_boundary(logged_client, db_session, unit, ok):
    r = _save(logged_client, unit=unit)
    if ok:
        assert r.status_code == 303 and _sensor(db_session).unit == unit
    else:
        assert r.status_code == 400 and _error(r) == "La unidad no puede tener más de 12 caracteres"
        assert _sensor(db_session).unit == "cm"


def test_minimum_above_maximum_even_by_a_thousandth_is_refused_and_equal_is_accepted(logged_client, db_session):
    r = _save(logged_client, valid_min="10.001", valid_max="10")
    assert r.status_code == 400 and _error(r) == "El mínimo válido no puede ser mayor que el máximo"
    assert _sensor(db_session).valid_max == 200
    assert _save(logged_client, valid_min="10", valid_max="10").status_code == 303
    row = _sensor(db_session)
    assert (row.valid_min, row.valid_max) == (10, 10)


def test_saving_the_stored_values_is_a_noop(logged_client, db_session):
    before = _version(db_session)
    r = _save(logged_client)
    assert r.status_code == 303
    assert _version(db_session) == before
    assert _config_events(db_session) == []


@pytest.mark.parametrize("name", ["", "   ", "  "])
def test_an_empty_name_is_refused(logged_client, db_session, name):
    r = _save(logged_client, name=name)
    assert r.status_code == 400 and _error(r) == "El nombre no puede estar vacío"
    assert _sensor(db_session).name == "Distancia"


def test_empty_unit_and_empty_bounds_are_stored_as_null_and_unchecked_means_disabled(logged_client, db_session):
    r = _save(logged_client, unit="", valid_min="", valid_max="  ", enabled=None)
    assert r.status_code == 303
    row = _sensor(db_session)
    assert row.unit is None and row.valid_min is None and row.valid_max is None and row.enabled is False


def test_unknown_sensor_answers_404_and_unknown_room_answers_400(logged_client, db_session):
    r = _save(logged_client, sensor_id=999)
    assert r.status_code == 404 and _error(r) == "Sensor no encontrado"
    r = _save(logged_client, room_id="7")
    assert r.status_code == 400 and _error(r) == "Habitación no válida"
    assert _save(logged_client, room_id="abc").status_code == 400
    assert _save(logged_client, room_id="99999999999999999999").status_code == 400
    assert _sensor(db_session).room_id == 1


def test_empty_room_stores_null_unless_a_rule_uses_the_sensor(logged_client, db_session):
    r = _save(logged_client, room_id="")
    assert r.status_code == 400
    assert _error(r) == "El sensor se usa en una regla de Sala: cambia la regla antes de moverlo"
    assert _sensor(db_session).room_id == 1
    _free_sensor(db_session)
    assert _save(logged_client, room_id="").status_code == 303
    assert _sensor(db_session).room_id is None


def test_a_sensor_with_a_rule_cannot_move_to_another_room(logged_client, db_session):
    other = _add_room(db_session)
    r = _save(logged_client, sensor_id=1, name="Luminosidad", unit="raw", valid_max="65535", room_id=str(other))
    assert r.status_code == 400
    assert _error(r) == "El sensor se usa en una regla de Sala: cambia la regla antes de moverlo"
    _free_sensor(db_session)
    assert _save(logged_client, room_id=str(other)).status_code == 303
    assert _sensor(db_session).room_id == other


@pytest.mark.parametrize("form", ["nfc", "nfd"])
def test_names_are_counted_and_stored_in_nfc(logged_client, db_session, form):
    typed = unicodedata.normalize("NFC" if form == "nfc" else "NFD", "Ñandú")
    assert (len(typed) == 5) == (form == "nfc")
    r = _save(logged_client, name=typed)
    assert r.status_code == 303
    stored = _sensor(db_session).name
    assert stored == "Ñandú" and len(stored) == 5 and unicodedata.is_normalized("NFC", stored)


def test_a_forty_character_name_in_nfd_counts_by_its_nfc_length(logged_client, db_session):
    typed = unicodedata.normalize("NFD", "Ñ" * 40)
    assert len(typed) == 80
    assert _save(logged_client, name=typed).status_code == 303
    assert _sensor(db_session).name == "Ñ" * 40


@pytest.mark.parametrize("field, message", [("name", "El nombre contiene caracteres no válidos"), ("unit", "La unidad contiene caracteres no válidos")])
@pytest.mark.parametrize("bad", ["a\nb", "a\tb", "a\x00b"])
def test_control_characters_are_refused(logged_client, db_session, field, message, bad):
    r = _save(logged_client, **{field: bad})
    assert r.status_code == 400 and _error(r) == message
    assert _sensor(db_session).name == "Distancia"


def test_names_are_rendered_escaped(logged_client, db_session):
    assert _save(logged_client, name="<b>x</b>").status_code == 303
    page = logged_client.get("/sensores").text
    assert "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page


def test_sensors_are_listed_by_id_and_rooms_by_id(logged_client, db_session):
    _add_room(db_session)
    page = logged_client.get("/sensores").text
    assert page.index('id="sensor-1"') < page.index('id="sensor-2"') < page.index('id="sensor-3"')
    first = page[page.index('id="sensor-1-room"') :]
    assert first.index(">Sala<") < first.index(">Cocina<")


def test_the_first_failing_check_wins_in_the_fixed_order(logged_client, db_session):
    r = _save(logged_client, name="", valid_min="abc")
    assert _error(r) == "El nombre no puede estar vacío"
    r = _save(logged_client, room_id="7", unit="u" * 13)
    assert _error(r) == "Habitación no válida"
    r = _save(logged_client, unit="u" * 13, valid_min="abc")
    assert _error(r) == "La unidad no puede tener más de 12 caracteres"
    r = _save(logged_client, valid_min="abc", valid_max="xyz")
    assert _error(r) == "El mínimo válido debe ser un número"
    r = _save(logged_client, valid_min="5", valid_max="xyz")
    assert _error(r) == "El máximo válido debe ser un número"
    r = _save(logged_client, valid_min="5", valid_max="4", room_id="")
    assert _error(r) == "El mínimo válido no puede ser mayor que el máximo"


@pytest.mark.parametrize("bad", ["abc", "nan", "NaN", "inf", "-inf", "1e999"])
def test_bounds_refuse_non_numbers(logged_client, db_session, bad):
    assert _error(_save(logged_client, valid_min=bad)) == "El mínimo válido debe ser un número"
    assert _error(_save(logged_client, valid_max=bad)) == "El máximo válido debe ser un número"
    assert _sensor(db_session).valid_max == 200


def test_decimal_comma_survives_a_save_and_is_shown_back_in_full(logged_client, db_session):
    assert _save(logged_client, valid_min="12,25", valid_max="99.125").status_code == 303
    row = _sensor(db_session)
    assert (row.valid_min, row.valid_max) == (12.25, 99.125)
    page = logged_client.get("/sensores").text
    assert 'value="12,25"' in page and 'value="99,125"' in page


def test_the_editor_never_writes_hardware_columns(logged_client, db_session):
    before = _sensor(db_session)
    hw = (before.pin, before.driver, before.params_json, before.poll_ms, before.deadband)
    data = _form(name="Otro nombre", pin="99", driver="x", deadband="7", poll_ms="1", params_json="{}")
    assert logged_client.post("/sensores/3", data=data).status_code == 303
    after = _sensor(db_session)
    assert (after.pin, after.driver, after.params_json, after.poll_ms, after.deadband) == hw
    assert after.name == "Otro nombre"


def test_the_update_function_has_no_hardware_parameters():
    import inspect

    params = set(inspect.signature(control.update_sensor).parameters)
    assert not params & {"pin", "driver", "params_json", "poll_ms", "deadband"}


def test_disabling_a_sensor_resolves_its_range_and_stale_alerts(logged_client, db_session):
    _set_value(db_session, 200)
    assert _save(logged_client, valid_max="100").status_code == 303
    from backend.app import alerts
    from datetime import datetime, timezone

    alerts.open_alert(db_session, "sensor_stale", "x", datetime.now(timezone.utc), room_id=1, sensor_id=3)
    db_session.commit()
    assert len(_active(db_session, "out_of_range")) == 1 and len(_active(db_session, "sensor_stale")) == 1
    assert _save(logged_client, valid_max="100", enabled=None).status_code == 303
    assert _active(db_session, "out_of_range") == [] and _active(db_session, "sensor_stale") == []
    # enabling again re-checks the last value at once
    assert _save(logged_client, valid_max="100").status_code == 303
    assert len(_active(db_session, "out_of_range")) == 1


def test_a_refusal_rerenders_what_was_typed_and_changes_nothing(logged_client, db_session):
    before = _version(db_session)
    r = _save(logged_client, name="Mi nombre", unit="zz", valid_min="5", valid_max="x", enabled=None)
    assert r.status_code == 400 and 'role="alert"' in r.text
    form = r.text[r.text.index('action="/sensores/3"') :]
    form = form[: form.index("</form>")]
    assert 'value="Mi nombre"' in form and 'value="zz"' in form and 'value="5"' in form and 'value="x"' in form
    assert "checked" not in form
    assert _version(db_session) == before
    assert _sensor(db_session).name == "Distancia" and _config_events(db_session) == []
    # the other sensors' cards keep their stored values
    assert 'value="Luminosidad"' in r.text


def test_sensor_routes_without_a_session_redirect_to_login(client):
    assert client.get("/sensores").status_code == 303
    r = client.post("/sensores/3", data=_form())
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_the_page_has_a_live_value_cell_per_sensor(logged_client):
    page = logged_client.get("/sensores").text
    for sid in (1, 2, 3):
        assert 'id="sensor-%d-value"' % sid in page
    assert "/static/dashboard.js" in page and "Sensores" in page


# ------------------------------------------------------------------ tracer, real server and simulator (keep last)

def _poll(check, timeout_s, step_s=0.1):
    start = time.monotonic()
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() - start >= timeout_s:
            return None
        time.sleep(step_s)


def test_sensor_edits_reach_alerts_and_the_simulator(backend_server):
    host, port = backend_server
    opener, _ = _register(host, port)
    engine = make_engine(os.environ["TEST_DATABASE_URL"])
    Session = sessionmaker(engine, expire_on_commit=False)
    env = dict(os.environ, DEVICE_TOKEN=TEST_TOKEN)
    sim = subprocess.Popen(
        [sys.executable, str(SIMULATOR), "--host", host, "--port", str(port), "--period", "400", "--seconds", "40"],
        cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    def read(fn):
        with Session() as s:
            return fn(s)

    try:
        assert _poll(lambda: read(lambda s: s.get(Sensor, 3).last_value) == 200.0, 15), "the simulator never reported 200 cm"
        base = read(control.get_config_version)

        _post(opener, host, port, "/sensores/3", **_form(valid_max="100"))
        found = _poll(lambda: read(lambda s: _active(s, "out_of_range")), SYNC_S + HARNESS_SLACK_S)
        assert found, "no out_of_range alert within %.1f s" % (SYNC_S + HARNESS_SLACK_S)

        _post(opener, host, port, "/sensores/3", **_form(valid_max="100", name="Distancia frontal"))
        assert read(control.get_config_version) == base + 1

        def applied():
            return read(lambda s: s.scalar(select(Device.applied_version))) == base + 1

        assert _poll(applied, SYNC_S + HARNESS_SLACK_S), "the simulator never applied the new version"

        _post(opener, host, port, "/sensores/3", **_form(valid_max="250", name="Distancia frontal"))
        assert read(lambda s: _active(s, "out_of_range")) == []
    finally:
        sim.kill()
        sim.wait(timeout=5)
        engine.dispose()
