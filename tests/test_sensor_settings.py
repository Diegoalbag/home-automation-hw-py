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

LUMINOSIDAD = {"name": "Luminosidad", "room_id": "1", "unit": "raw", "enabled": "1", "valid_min": "0", "valid_max": "65535"}


def _form(**over):
    data = dict(LUMINOSIDAD)
    data.update(over)
    return {k: v for k, v in data.items() if v is not None}


def _save(client, sensor_id=1, **over):
    return client.post("/sensores/%d" % sensor_id, data=_form(**over))


def _sensor(session, sensor_id=1):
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


def _active(session, type, sensor_id=1):
    session.rollback()
    return list(
        session.scalars(
            select(Alert).where(Alert.type == type, Alert.sensor_id == sensor_id, Alert.status.in_(("open", "acknowledged")))
        )
    )


def _set_value(session, value, sensor_id=1):
    session.rollback()
    session.get(Sensor, sensor_id).last_value = value
    session.commit()


def _add_room(session, name="Cocina"):
    session.rollback()
    room = Room(name=name, device_id=1)
    session.add(room)
    session.commit()
    return room.id


def _free_sensor(session, sensor_id=1):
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
    _set_value(db_session, 30000)
    r = _save(logged_client, valid_min="0", valid_max="20000")
    assert r.status_code == 303 and r.headers["location"] == "/sensores?ok=1"
    alerts = _active(db_session, "out_of_range")
    assert len(alerts) == 1 and "fuera de rango" in alerts[0].message
    assert _save(logged_client, valid_max="40000").status_code == 303
    assert _active(db_session, "out_of_range") == []


def test_a_rename_bumps_the_version_and_reaches_the_device_document(logged_client, db_session):
    before = _version(db_session)
    assert _save(logged_client, name="Luminosidad sala").status_code == 303
    assert _version(db_session) == before + 1
    body = {"device_id": "casa-sala", "config_version": before}
    r = logged_client.post("/api/device/sync", json=body, headers={"X-Device-Token": TEST_TOKEN})
    assert r.status_code == 200
    assert r.json()["config_version"] == before + 1
    names = {s["id"]: s["name"] for s in r.json()["config"]["sensors"]}
    assert names[1] == "Luminosidad sala"
    events = _config_events(db_session)
    assert len(events) == 1 and events[0].sensor_id == 1 and events[0].user_id is not None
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
        assert _sensor(db_session).name == "Luminosidad"


@pytest.mark.parametrize("unit, ok", [("u" * 12, True), ("u" * 13, False)])
def test_unit_length_boundary(logged_client, db_session, unit, ok):
    r = _save(logged_client, unit=unit)
    if ok:
        assert r.status_code == 303 and _sensor(db_session).unit == unit
    else:
        assert r.status_code == 400 and _error(r) == "La unidad no puede tener más de 12 caracteres"
        assert _sensor(db_session).unit == "raw"


def test_minimum_above_maximum_even_by_a_thousandth_is_refused_and_equal_is_accepted(logged_client, db_session):
    r = _save(logged_client, valid_min="10.001", valid_max="10")
    assert r.status_code == 400 and _error(r) == "El mínimo válido no puede ser mayor que el máximo"
    assert _sensor(db_session).valid_max == 65535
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
    assert _sensor(db_session).name == "Luminosidad"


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
    assert _sensor(db_session).name == "Luminosidad"


def test_names_are_rendered_escaped(logged_client, db_session):
    assert _save(logged_client, name="<b>x</b>").status_code == 303
    page = logged_client.get("/sensores").text
    assert "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page


def test_sensors_are_listed_by_id_and_rooms_by_id(logged_client, db_session):
    _add_room(db_session)
    page = logged_client.get("/sensores").text
    assert page.index('id="sensor-1"') < page.index('id="sensor-2"')
    assert 'id="sensor-3"' not in page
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
    assert _sensor(db_session).valid_max == 65535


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
    assert logged_client.post("/sensores/1", data=data).status_code == 303
    after = _sensor(db_session)
    assert (after.pin, after.driver, after.params_json, after.poll_ms, after.deadband) == hw
    assert after.name == "Otro nombre"


def test_the_update_function_has_no_hardware_parameters():
    import inspect

    params = set(inspect.signature(control.update_sensor).parameters)
    assert not params & {"pin", "driver", "params_json", "poll_ms", "deadband"}


def test_disabling_a_sensor_resolves_its_range_and_stale_alerts(logged_client, db_session):
    _set_value(db_session, 30000)
    assert _save(logged_client, valid_max="20000").status_code == 303
    from backend.app import alerts
    from datetime import datetime, timezone

    alerts.open_alert(db_session, "sensor_stale", "x", datetime.now(timezone.utc), room_id=1, sensor_id=1)
    db_session.commit()
    assert len(_active(db_session, "out_of_range")) == 1 and len(_active(db_session, "sensor_stale")) == 1
    assert _save(logged_client, valid_max="20000", enabled=None).status_code == 303
    assert _active(db_session, "out_of_range") == [] and _active(db_session, "sensor_stale") == []
    # enabling again re-checks the last value at once
    assert _save(logged_client, valid_max="20000").status_code == 303
    assert len(_active(db_session, "out_of_range")) == 1


def test_a_refusal_rerenders_what_was_typed_and_changes_nothing(logged_client, db_session):
    before = _version(db_session)
    r = _save(logged_client, name="Mi nombre", unit="zz", valid_min="5", valid_max="x", enabled=None)
    assert r.status_code == 400 and 'role="alert"' in r.text
    form = r.text[r.text.index('action="/sensores/1"') :]
    form = form[: form.index("</form>")]
    assert 'value="Mi nombre"' in form and 'value="zz"' in form and 'value="5"' in form and 'value="x"' in form
    assert "checked" not in form
    assert _version(db_session) == before
    assert _sensor(db_session).name == "Luminosidad" and _config_events(db_session) == []
    # the other sensors' cards keep their stored values
    assert 'value="Movimiento"' in r.text


def test_sensor_routes_without_a_session_redirect_to_login(client):
    assert client.get("/sensores").status_code == 303
    r = client.post("/sensores/1", data=_form())
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_the_page_has_a_live_value_cell_per_sensor(logged_client):
    page = logged_client.get("/sensores").text
    for sid in (1, 2):
        assert 'id="sensor-%d-value"' % sid in page
    assert "/static/dashboard.js" in page and "Sensores" in page


# ------------------------------------------------------------------ global parameters (CTRL-05)

SYNC_RANGE_MSG = "El intervalo de sincronización debe estar entre 500 y 60000 ms"
OFFLINE_RANGE_MSG = "El tiempo de desconexión debe estar entre 5 y 600 s"
SYNC_INT_MSG = "El intervalo de sincronización debe ser un número entero de milisegundos"
OFFLINE_INT_MSG = "El tiempo de desconexión debe ser un número entero de segundos"
DOUBLE_MSG = "El tiempo de desconexión debe ser al menos el doble del intervalo de sincronización"


def _settings(client, sync_ms="1000", offline="15"):
    return client.post("/ajustes", data={"sync_ms": sync_ms, "offline_timeout_s": offline})


def _stored(session):
    session.rollback()
    return control.get_settings(session)


def test_a_new_sync_interval_bumps_the_version_once_and_reaches_the_device(logged_client, db_session):
    before = _version(db_session)
    r = _settings(logged_client, "2000", "15")
    assert r.status_code == 303 and r.headers["location"] == "/ajustes?ok=1"
    assert _version(db_session) == before + 1
    assert _stored(db_session) == {"sync_ms": 2000, "offline_timeout_s": 15}
    body = {"device_id": "casa-sala", "config_version": before}
    sync = logged_client.post("/api/device/sync", json=body, headers={"X-Device-Token": TEST_TOKEN})
    assert sync.status_code == 200 and sync.json()["config"]["sync_ms"] == 2000


def test_the_offline_timeout_alone_saves_without_a_bump_and_unchanged_is_a_noop(logged_client, db_session):
    before = _version(db_session)
    assert _settings(logged_client, "1000", "20").status_code == 303
    assert _version(db_session) == before
    assert _stored(db_session)["offline_timeout_s"] == 20
    assert len(_config_events(db_session)) == 1
    assert _settings(logged_client, "1000", "20").status_code == 303
    assert _version(db_session) == before and len(_config_events(db_session)) == 1


@pytest.mark.parametrize("sync_ms, ok", [("500", True), ("60000", True), ("499", False), ("60001", False)])
def test_sync_interval_range(logged_client, db_session, sync_ms, ok):
    r = _settings(logged_client, sync_ms, "600")
    if ok:
        assert r.status_code == 303 and _stored(db_session)["sync_ms"] == int(sync_ms)
    else:
        assert r.status_code == 400 and _error(r) == SYNC_RANGE_MSG
        assert _stored(db_session)["sync_ms"] == 1000


@pytest.mark.parametrize("offline, sync_ms, ok", [("5", "500", True), ("600", "1000", True), ("4", "1000", False), ("601", "1000", False)])
def test_offline_timeout_range(logged_client, db_session, offline, sync_ms, ok):
    r = _settings(logged_client, sync_ms, offline)
    if ok:
        assert r.status_code == 303 and _stored(db_session)["offline_timeout_s"] == int(offline)
    else:
        assert r.status_code == 400 and _error(r) == OFFLINE_RANGE_MSG
        assert _stored(db_session)["offline_timeout_s"] == 15


def test_the_offline_timeout_must_be_at_least_two_sync_intervals(logged_client, db_session):
    assert _settings(logged_client, "5000", "10").status_code == 303
    r = _settings(logged_client, "5000", "9")
    assert r.status_code == 400 and _error(r) == DOUBLE_MSG
    assert _stored(db_session) == {"sync_ms": 5000, "offline_timeout_s": 10}
    r = _settings(logged_client, "60000", "119")
    assert r.status_code == 400 and _error(r) == DOUBLE_MSG
    assert _settings(logged_client, "60000", "120").status_code == 303


@pytest.mark.parametrize("bad", ["", "  ", "1000.5", "1e3", "-1", "+5", "1,5", "\uff11\uff10\uff10\uff10", "abc", "99999999999999999999" * 300])
def test_only_ascii_whole_numbers_are_accepted(logged_client, db_session, bad):
    r = _settings(logged_client, sync_ms=bad)
    assert r.status_code == 400
    assert _error(r) in (SYNC_INT_MSG, SYNC_RANGE_MSG)
    if bad.strip() and bad[0] != "9":
        assert _error(r) == SYNC_INT_MSG
    r = _settings(logged_client, offline=bad)
    assert r.status_code == 400
    assert _error(r) in (OFFLINE_INT_MSG, OFFLINE_RANGE_MSG)
    if bad.strip() and bad[0] != "9":
        assert _error(r) == OFFLINE_INT_MSG
    assert _stored(db_session) == {"sync_ms": 1000, "offline_timeout_s": 15}


def test_empty_fields_get_the_whole_number_messages(logged_client, db_session):
    assert _error(_settings(logged_client, sync_ms="")) == SYNC_INT_MSG
    assert _error(_settings(logged_client, offline="")) == OFFLINE_INT_MSG


def test_settings_first_failing_check_wins_in_the_fixed_order(logged_client, db_session):
    assert _error(_settings(logged_client, "x", "y")) == SYNC_INT_MSG
    assert _error(_settings(logged_client, "499", "y")) == SYNC_RANGE_MSG
    assert _error(_settings(logged_client, "1000", "y")) == OFFLINE_INT_MSG
    assert _error(_settings(logged_client, "1000", "4")) == OFFLINE_RANGE_MSG
    page = logged_client.get("/ajustes").text
    assert page.index("Intervalo de sincronización") < page.index("Tiempo para considerar desconectado")


def test_a_missing_offline_row_reads_fifteen(logged_client, db_session):
    from backend.app import alerts
    from backend.app.models import Setting

    db_session.rollback()
    db_session.delete(db_session.get(Setting, "offline_timeout_s"))
    db_session.commit()
    assert control.get_settings(db_session)["offline_timeout_s"] == 15
    assert alerts.offline_timeout_s(db_session) == 15
    page = logged_client.get("/ajustes").text
    assert 'name="offline_timeout_s"' in page and 'value="15"' in page


def test_the_badge_threshold_follows_the_sync_interval(logged_client, db_session):
    from datetime import datetime, timedelta, timezone

    from tests.test_sync import _device, _req

    t0 = datetime.now(timezone.utc)
    control.record_sync(db_session, _device(db_session), _req(), t0)
    db_session.commit()
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=4.9))["device"]["online"] is True
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=5.0))["device"]["online"] is False
    assert _settings(logged_client, "5000", "15").status_code == 303
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=9.9))["device"]["online"] is True
    assert control.snapshot(db_session, now=t0 + timedelta(seconds=10.0))["device"]["online"] is False


def test_each_changing_save_adds_one_event_and_a_refusal_adds_none(logged_client, db_session):
    before = _version(db_session)
    assert _settings(logged_client, "5000", "20").status_code == 303
    events = _config_events(db_session)
    assert len(events) == 1 and events[0].user_id is not None and '"what": "settings"' in events[0].payload_json
    assert _settings(logged_client, "5000", "9").status_code == 400
    assert _settings(logged_client, "x", "y").status_code == 400
    assert len(_config_events(db_session)) == 1
    assert _version(db_session) == before + 1
    assert _stored(db_session) == {"sync_ms": 5000, "offline_timeout_s": 20}


def test_a_refusal_rerenders_what_was_typed(logged_client, db_session):
    r = _settings(logged_client, "5000", "9")
    assert r.status_code == 400 and 'value="5000"' in r.text and 'value="9"' in r.text


def test_settings_routes_without_a_session_redirect_to_login(client):
    assert client.get("/ajustes").status_code == 303
    r = client.post("/ajustes", data={"sync_ms": "1000", "offline_timeout_s": "15"})
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_the_settings_page_shows_the_help_and_the_nav_links(logged_client):
    page = logged_client.get("/ajustes").text
    assert "/ajustes" in page and "Guardar" in page and "500" in page and "60000" in page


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
        assert _poll(lambda: read(lambda s: s.get(Sensor, 1).last_value) is not None, 15), "the simulator never reported sensor 1"
        base = read(control.get_config_version)

        _post(opener, host, port, "/sensores/1", **_form(valid_max="1000"))
        found = _poll(lambda: read(lambda s: _active(s, "out_of_range")), SYNC_S + HARNESS_SLACK_S)
        assert found, "no out_of_range alert within %.1f s" % (SYNC_S + HARNESS_SLACK_S)

        _post(opener, host, port, "/sensores/1", **_form(valid_max="1000", name="Luminosidad sala"))
        assert read(control.get_config_version) == base + 1

        def applied():
            return read(lambda s: s.scalar(select(Device.applied_version))) == base + 1

        assert _poll(applied, SYNC_S + HARNESS_SLACK_S), "the simulator never applied the new version"

        _post(opener, host, port, "/sensores/1", **_form(valid_max="65535", name="Luminosidad sala"))
        assert read(lambda s: _active(s, "out_of_range")) == []
    finally:
        sim.kill()
        sim.wait(timeout=5)
        engine.dispose()
