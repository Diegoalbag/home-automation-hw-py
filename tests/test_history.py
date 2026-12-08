"""History, charts and the report (RPT-01..04): the demo seeder, the filters, the series and the aggregates."""
import html as html_lib
import json
import re
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.orm import sessionmaker

from backend.app import alerts, control, demo_history, history, records
from backend.app.db import make_engine
from backend.app.main import SyncRequest
from backend.app.models import Alert, Event, Reading, Room, Sensor
from backend.app.seed import load_config
from tests.conftest import TEST_TOKEN

UTC = timezone.utc
END = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _range(desde, hasta=None):
    return history.parse_range(desde, hasta or desde)[:2]


def _add_readings(session, sensor_id, stamps, source="board", value=1.0):
    session.execute(
        insert(Reading),
        [{"sensor_id": sensor_id, "value": value + i, "ts": ts, "source": source} for i, ts in enumerate(stamps)],
    )
    session.commit()


def _count(session, model, source=None):
    stmt = select(func.count()).select_from(model)
    if source:
        stmt = stmt.where(model.source == source)
    return session.scalar(stmt)


def _times(page_html):
    return re.findall(r"<time>([^<]+)</time>", page_html)


# ------------------------------------------------------------------ the tracer (RPT-04, RPT-01)

def test_demo_history_fills_the_history_page_labelled_simulado(logged_client, db_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", db_url)
    demo_history.main(["--hours", "6"])
    out = capsys.readouterr().out
    assert re.search(r"Historial de demostración: [1-9]\d* lecturas, [1-9]\d* eventos, [1-9]\d* alertas", out)
    assert "rotulado «simulado»" in out
    assert db_url not in out and "postgresql" not in out

    page = logged_client.get("/historial")
    assert page.status_code == 200
    assert "Lecturas" in page.text and "simulado" in page.text
    assert len(_times(page.text)) == history.PER_PAGE
    assert "Luminosidad" in page.text and "Sala" in page.text

    events = logged_client.get("/historial?tipo=eventos")
    assert events.status_code == 200
    assert "simulado" in events.text
    assert "Dispositivo casa-sala desconectado" in events.text


# ------------------------------------------------------------------ the seeder (RPT-04)

def test_generate_is_deterministic_and_keeps_rows_by_the_storage_rule():
    config = load_config()
    one = demo_history.generate(config, END, hours=24)
    two = demo_history.generate(config, END, hours=24)
    assert one == two
    assert demo_history.generate(config, END, hours=24, seed=8) != one
    deadband = {s["id"]: s.get("deadband", 0) for s in config["sensors"]}
    for sensor in config["sensors"]:
        sid = sensor["id"]
        rows = [r for r in one["readings"] if r["sensor_id"] == sid]
        assert rows and len(rows) <= one["candidates"][sid]
        for prev, cur in zip(rows, rows[1:]):
            assert records.should_store(prev["value"], prev["ts"], cur["value"], cur["ts"], deadband[sid])
    assert {r["source"] for r in one["readings"]} == {"demo"}
    assert {e["source"] for e in one["events"]} == {"demo"}
    start = END - timedelta(hours=24)
    assert all(start <= r["ts"] <= END for r in one["readings"])


def test_a_sparser_step_still_follows_the_storage_rule():
    config = load_config()
    data = demo_history.generate(config, END, hours=2, step_s=5)
    deadbands = {sd["id"]: sd["deadband"] for sd in config["sensors"]}
    for sid in (1, 2):
        rows = [r for r in data["readings"] if r["sensor_id"] == sid]
        assert len(rows) < data["candidates"][sid]  # steps shorter than the heartbeat are dropped
        for prev, cur in zip(rows, rows[1:]):
            assert records.should_store(prev["value"], prev["ts"], cur["value"], cur["ts"], deadbands[sid])


def test_seeder_twice_keeps_counts_and_never_touches_board_or_app_rows(db_session):
    config = control.build_device_config(db_session)
    inside = END - timedelta(hours=1)
    db_session.add(Reading(sensor_id=1, value=5.0, ts=inside, source="board"))
    db_session.add(Reading(sensor_id=1, value=6.0, ts=inside, source="sim"))
    db_session.add(Event(ts=inside, type="mode", room_id=1, payload_json='{"mode": "auto"}', source="app"))
    db_session.add(Alert(ts=inside, type="out_of_range", room_id=1, sensor_id=1, message="x", source="board"))
    db_session.commit()
    before = {m: _count(db_session, m) for m in (Reading, Event, Alert)}

    first = demo_history.write(db_session, demo_history.generate(config, END, hours=6))
    counts_one = {m: _count(db_session, m, "demo") for m in (Reading, Event, Alert)}
    second = demo_history.write(db_session, demo_history.generate(config, END, hours=6))
    counts_two = {m: _count(db_session, m, "demo") for m in (Reading, Event, Alert)}

    assert first == second
    assert counts_one == counts_two
    assert counts_one[Reading] == first["readings"] and counts_one[Event] == first["events"] and counts_one[Alert] == first["alerts"]
    for model, source_count in before.items():
        assert _count(db_session, model) - _count(db_session, model, "demo") == source_count
    foreign = db_session.scalars(select(Reading).where(Reading.source.in_(("board", "sim"))).order_by(Reading.source)).all()
    assert [(r.source, r.value) for r in foreign] == [("board", 5.0), ("sim", 6.0)]
    assert db_session.scalar(select(func.count()).select_from(Event).where(Event.source == "app")) == 1
    assert db_session.scalar(select(func.count()).select_from(Alert).where(Alert.source == "board")) == 1


def test_seeded_alerts_are_all_resolved(db_session):
    config = control.build_device_config(db_session)
    data = demo_history.generate(config, END, hours=24)
    assert len(data["alerts"]) == 3  # two outages and one stale sensor
    assert sorted(a["type"] for a in data["alerts"]) == ["device_offline", "device_offline", "sensor_stale"]
    for a in data["alerts"]:
        assert a["status"] == "resolved" and a["resolved_at"] >= a["ts"] and a["source"] == "demo"
    demo_history.write(db_session, data)
    rows = db_session.scalars(select(Alert)).all()
    assert rows and all(a.status == "resolved" and a.resolved_at >= a.ts and a.source == "demo" for a in rows)
    # a real alert is not blocked by uq_alert_open
    now = datetime.now(UTC)
    assert alerts.open_alert(db_session, "device_offline", "real", now, severity="critical", source="board") is not None
    db_session.rollback()


def test_seeded_outages_leave_gaps_and_events():
    data = demo_history.generate(load_config(), END, hours=24)
    offline = [e for e in data["events"] if e["type"] == "device_offline"]
    online = [e for e in data["events"] if e["type"] == "device_online"]
    assert len(offline) == 2 and len(online) == 2
    for down, up in zip(offline, online):
        assert up["ts"] - down["ts"] in (timedelta(seconds=180), timedelta(seconds=60))
        assert not [r for r in data["readings"] if down["ts"] <= r["ts"] < up["ts"]]


def test_seeded_light_events_alternate_with_engine_reasons():
    data = demo_history.generate(load_config(), END, hours=24)
    lights = [e for e in data["events"] if e["type"] == "light"]
    assert lights, "a day of data must switch the light at least once"
    reasons = {"manual", "default", "auto:trigger", "auto:hold", "auto:idle", "auto:dwell"}
    states = []
    for e in lights:
        payload = json.loads(e["payload_json"])
        assert payload["reason"] in reasons
        states.append(payload["on"])
    assert states[0] is True
    assert all(a != b for a, b in zip(states, states[1:]))


def test_cli_refuses_missing_url_and_bad_hours(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit) as stop:
        demo_history.main([])
    assert stop.value.code == 2
    assert "Falta DATABASE_URL" in capsys.readouterr().err
    for bad in ("0", "169", "abc"):
        with pytest.raises(SystemExit) as stop:
            demo_history.main(["--hours", bad])
        assert stop.value.code == 2
        assert "--hours debe estar entre 1 y 168" in capsys.readouterr().err


def test_cli_with_no_sensors_says_so(db_url, db_session, monkeypatch, capsys):
    from sqlalchemy import delete

    from backend.app.models import Rule

    db_session.execute(delete(Rule))
    db_session.execute(delete(Sensor))
    db_session.commit()
    monkeypatch.setenv("DATABASE_URL", db_url)
    with pytest.raises(SystemExit) as stop:
        demo_history.main(["--hours", "1"])
    assert stop.value.code == 2
    assert "La base no tiene sensores: ejecuta primero python -m backend.app.seed" in capsys.readouterr().err


# ------------------------------------------------------------------ the page (RPT-01)

def test_a_reading_at_the_start_is_listed_and_one_at_the_end_is_not(db_session):
    start, end = _range("2026-11-10")
    _add_readings(db_session, 1, [start - timedelta(seconds=1), start, end - timedelta(seconds=1), end])
    result = history.readings_page(db_session, start, end)
    assert result["total"] == 2
    local = lambda ts: ts.astimezone().strftime("%d/%m/%Y %H:%M:%S")
    assert [r["time_text"] for r in result["rows"]] == [local(end - timedelta(seconds=1)), local(start)]


def test_rows_are_newest_first_by_time_then_id(db_session):
    start, end = _range("2026-11-10")
    ts = start + timedelta(hours=1)
    _add_readings(db_session, 1, [ts, ts, ts + timedelta(seconds=5)])
    rows = history.readings_page(db_session, start, end)["rows"]
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids, reverse=True)  # the two readings at the same time come by id, newest id first
    assert rows[0]["time_text"] != rows[1]["time_text"] == rows[2]["time_text"]


def test_filters_by_room_and_sensor_narrow_the_rows(logged_client, db_session):
    start, end = _range("2026-11-10")
    db_session.add(Room(id=2, name="Cocina", device_id=1))
    db_session.flush()
    db_session.add(Sensor(id=4, room_id=2, device_id=1, name="Humo", driver="digital", unit="ppm"))
    db_session.commit()
    _add_readings(db_session, 1, [start + timedelta(minutes=i) for i in range(3)])
    _add_readings(db_session, 4, [start + timedelta(minutes=10 + i) for i in range(5)])
    base = "/historial?desde=2026-11-10&hasta=2026-11-10"
    assert len(_times(logged_client.get(base).text)) == 8
    only_kitchen = logged_client.get(base + "&habitacion=2").text
    assert len(_times(only_kitchen)) == 5 and "<td>Humo</td>" in only_kitchen and "<td>Luminosidad</td>" not in only_kitchen
    only_sensor = logged_client.get(base + "&sensor=1").text
    assert len(_times(only_sensor)) == 3
    crossed = logged_client.get(base + "&habitacion=2&sensor=1")
    assert crossed.status_code == 200 and not _times(crossed.text)
    assert "No hay lecturas para estos filtros" in crossed.text
    assert "No hay eventos para estos filtros" in logged_client.get(base + "&tipo=eventos").text


def test_events_are_listed_in_spanish_with_the_simulated_tag(logged_client, db_session):
    start, _ = _range("2026-11-10")
    records.add_event(db_session, "light", ts=start + timedelta(hours=1), room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="demo")
    records.add_event(db_session, "light", ts=start + timedelta(hours=2), room_id=1, payload={"on": False, "reason": "auto:idle"}, source="board")
    db_session.commit()
    page = logged_client.get("/historial?tipo=eventos&desde=2026-11-10&hasta=2026-11-10").text
    assert "Sala: luz encendida (regla automática)" in page and "Sala: luz apagada (regla automática)" in page
    assert page.count('class="tag-sim"') == 1  # only the demo row carries the tag


def test_pagination_clamps_and_keeps_the_filters(logged_client, db_session):
    start, _ = _range("2026-11-10")
    _add_readings(db_session, 1, [start + timedelta(seconds=i) for i in range(120)])
    base = "/historial?sensor=1&desde=2026-11-10&hasta=2026-11-10"
    first = logged_client.get(base).text
    assert "Página 1 de 3" in first and len(_times(first)) == 50 and "Anterior" not in first
    assert "Siguiente" in first
    link = html_lib.unescape(re.search(r'href="(/historial\?[^"]*)">Siguiente', first).group(1))
    assert "tipo=lecturas" in link and "sensor=1" in link and "desde=2026-11-10" in link
    assert "hasta=2026-11-10" in link and "pagina=2" in link
    last = logged_client.get(base + "&pagina=9").text
    assert "Página 3 de 3" in last and len(_times(last)) == 20 and "Siguiente" not in last
    prev = html_lib.unescape(re.search(r'href="(/historial\?[^"]*)">Anterior', last).group(1))
    assert "pagina=2" in prev and "sensor=1" in prev
    assert "Página 1 de 3" in logged_client.get(base + "&pagina=abc").text
    assert "Página 1 de 3" in logged_client.get(base + "&pagina=0").text
    assert "Página 1 de 3" in logged_client.get(base + "&pagina=-4").text


def test_an_empty_range_shows_page_one_of_one(logged_client):
    page = logged_client.get("/historial?desde=2020-01-01&hasta=2020-01-02").text
    assert "Página 1 de 1" in page and "No hay lecturas para estos filtros" in page


@pytest.mark.parametrize(
    "query, message",
    [
        ("desde=2026-13-01", "Fecha no válida: usa el formato AAAA-MM-DD"),
        ("hasta=ayer", "Fecha no válida: usa el formato AAAA-MM-DD"),
        ("desde=20261101&hasta=2026-11-02", "Fecha no válida: usa el formato AAAA-MM-DD"),
        ("desde=2026-11-05&hasta=2026-11-04", "La fecha inicial no puede ser posterior a la final"),
        ("desde=2026-10-01&hasta=2026-11-01", "El rango no puede superar 31 días"),
        ("sensor=x", "Sensor no válido"),
        ("sensor=999", "Sensor no válido"),
        ("sensor=-1", "Sensor no válido"),
        ("habitacion=x", "Habitación no válida"),
        ("habitacion=999", "Habitación no válida"),
        ("tipo=otro", "Tipo no válido"),
    ],
)
def test_bad_filters_are_refused_in_spanish(logged_client, query, message):
    r = logged_client.get("/historial?" + query)
    assert r.status_code == 400
    assert message in html_lib.unescape(r.text)
    assert 'class="error"' in r.text


def test_a_range_of_exactly_31_days_is_accepted(logged_client):
    assert logged_client.get("/historial?desde=2026-10-01&hasta=2026-10-31").status_code == 200
    assert history.parse_range("2026-10-01", "2026-10-31")[2:] == ("2026-10-01", "2026-10-31")


def test_the_default_range_is_yesterday_to_today():
    today = datetime(2026, 12, 6).date()
    start, end, desde, hasta = history.parse_range("", "", today=today)
    assert (desde, hasta) == ("2026-12-05", "2026-12-06")
    assert end - start == timedelta(days=2)


def test_parse_helpers_only_take_ascii_numbers():
    assert history.parse_id("", "m") is None
    assert history.parse_id(" 12 ", "m") == 12
    for bad in ("x", "1.5", "-3", "١٢", "1e3", "99999999999"):
        with pytest.raises(ValueError, match="^m$"):
            history.parse_id(bad, "m")
    assert [history.parse_page(p) for p in ("3", "", "abc", "0", "-2", "٣")] == [3, 1, 1, 1, 1, 1]


def test_the_history_page_needs_a_login(client):
    r = client.get("/historial")
    assert r.status_code == 303 and r.headers["location"] == "/login"


# ------------------------------------------------------------------ chart series (RPT-02)

def _add_values(session, sensor_id, pairs, source="board"):
    session.execute(
        insert(Reading),
        [{"sensor_id": sensor_id, "value": v, "ts": ts, "source": source} for ts, v in pairs],
    )
    session.commit()


def _payloads(page):
    found = re.findall(r'<script type="application/json" class="series" id="series-(\d+)">(.*?)</script>', page, re.S)
    return [(int(i), json.loads(body)) for i, body in found]


def test_series_orders_by_time_then_id_and_keeps_equal_times(db_session):
    start, end = _range("2026-11-10")
    ts = start + timedelta(hours=1)
    _add_values(db_session, 1, [(ts + timedelta(seconds=10), 1.0), (ts, 2.0), (ts, 3.0)])
    result = history.series(db_session, 1, start, end)
    assert [p[1] for p in result["points"]] == [2.0, 3.0, 1.0]
    assert result["count"] == 3 and result["sim"] is False
    assert result["points"][0][0] == int(ts.timestamp() * 1000)


def test_series_range_is_half_open_and_marks_simulated_data(db_session):
    start, end = _range("2026-11-10")
    _add_values(db_session, 1, [(start - timedelta(seconds=1), 1.0), (start, 2.0), (end - timedelta(seconds=1), 3.0)])
    _add_values(db_session, 1, [(end, 4.0)], source="demo")
    result = history.series(db_session, 1, start, end)
    assert [p[1] for p in result["points"]] == [2.0, 3.0]
    assert result["sim"] is False
    _add_values(db_session, 1, [(start + timedelta(hours=1), 5.0)], source="sim")
    assert history.series(db_session, 1, start, end)["sim"] is True


def test_series_samples_by_stride_and_keeps_the_last_point(db_session):
    start, end = _range("2026-11-10")
    stamps = [start + timedelta(seconds=i) for i in range(4000)]
    _add_values(db_session, 1, [(t, float(i + 1)) for i, t in enumerate(stamps)])
    result = history.series(db_session, 1, start, end)
    assert history.MAX_POINTS == 1500 and result["count"] == 4000
    assert len(result["points"]) <= history.MAX_POINTS + 1
    assert result["points"][-1] == [int(stamps[-1].timestamp() * 1000), 4000.0]
    assert [p[0] for p in result["points"]] == sorted(p[0] for p in result["points"])


def test_series_stride_adds_the_last_point_when_it_was_skipped(db_session):
    start, end = _range("2026-11-10")
    _add_values(db_session, 2, [(start + timedelta(seconds=i), float(i + 1)) for i in range(26)])
    result = history.series(db_session, 2, start, end, max_points=10)
    assert [p[1] for p in result["points"]] == [1.0, 4.0, 7.0, 10.0, 13.0, 16.0, 19.0, 22.0, 25.0, 26.0]
    assert len(history.series(db_session, 2, start, end, max_points=26)["points"]) == 26


def test_series_of_an_empty_sensor(db_session):
    start, end = _range("2026-11-10")
    assert history.series(db_session, 2, start, end) == {"points": [], "sim": False, "count": 0}


def test_charts_page_has_one_card_per_sensor_in_id_order(logged_client, db_session):
    start, _ = _range("2026-11-10")
    _add_values(db_session, 2, [(start + timedelta(hours=1), 1.0)])
    page = logged_client.get("/graficas?desde=2026-11-10&hasta=2026-11-10")
    assert page.status_code == 200
    payloads = _payloads(page.text)
    assert [i for i, _ in payloads] == [1, 2]
    by_id = dict(payloads)
    assert by_id[2]["points"] == [[int((start + timedelta(hours=1)).timestamp() * 1000), 1.0]]  # one reading: one point
    assert by_id[1]["points"] == []
    assert by_id[1]["name"] == "Luminosidad" and by_id[2]["driver"] == "digital"
    assert by_id[2]["unit"] == ""  # a null unit shows empty
    assert page.text.count("Sin datos en este rango") == 1
    assert page.text.count("<canvas") == 1 and 'id="chart-2"' in page.text and 'id="chart-1"' not in page.text
    assert page.text.index("/static/vendor/chart.umd.min.js") < page.text.index("/static/charts.js")


def test_charts_page_escapes_sensor_names_in_the_json(logged_client, db_session):
    start, _ = _range("2026-11-10")
    db_session.get(Sensor, 1).name = "</script><b>x</b>"
    db_session.commit()
    _add_values(db_session, 1, [(start + timedelta(hours=1), 1.0)])
    page = logged_client.get("/graficas?desde=2026-11-10&hasta=2026-11-10").text
    assert "</script><b>" not in page
    assert dict(_payloads(page))[1]["name"] == "</script><b>x</b>"


def test_charts_mark_simulated_series(logged_client, db_session):
    start, _ = _range("2026-11-10")
    _add_values(db_session, 1, [(start + timedelta(hours=1), 1.0)], source="demo")
    page = logged_client.get("/graficas?desde=2026-11-10&hasta=2026-11-10").text
    assert "incluye datos simulados" in page and dict(_payloads(page))[1]["sim"] is True


@pytest.mark.parametrize("path", ["/graficas", "/reporte"])
def test_charts_and_report_refuse_bad_dates_and_need_a_login(logged_client, client, path):
    bad = logged_client.get(path + "?desde=2026-13-01")
    assert bad.status_code == 400 and "Fecha no válida: usa el formato AAAA-MM-DD" in bad.text
    assert logged_client.get(path + "?desde=2026-11-05&hasta=2026-11-01").status_code == 400
    assert logged_client.get(path + "?desde=2026-09-01&hasta=2026-11-01").status_code == 400
    assert logged_client.get(path + "?desde=2026-10-01&hasta=2026-10-31").status_code == 200
    client.cookies.clear()
    r = client.get(path)
    assert r.status_code == 303 and r.headers["location"] == "/login"


# ------------------------------------------------------------------ light time and the report (RPT-03)

T0 = datetime(2026, 11, 10, 0, 0, tzinfo=UTC)
H = timedelta(hours=1)


def _on(*pairs):
    return [(T0 + timedelta(minutes=m), on) for m, on in pairs]


def test_light_on_seconds_cases():
    start, end, now = T0, T0 + 24 * H, T0 + 48 * H
    f = history.light_on_seconds
    assert f(_on((30, False)), True, start, end, now) == 1800  # began before the start: clipped to it
    assert f(_on((60, True)), False, start, end, T0 + 10 * H) == 9 * 3600  # still on: clipped to now
    assert f(_on((60, True)), False, start, end, now) == 23 * 3600  # still on: clipped to the end
    assert f(_on((10, True), (20, True), (40, False)), False, start, end, now) == 30 * 60  # on, on, off counts once
    assert f(_on((10, True), (10, False)), False, start, end, now) == 0  # same instant
    assert f([], False, start, end, now) == 0
    assert f([], True, start, end, now) == 24 * 3600
    assert f(_on((10, True), (20, False), (30, True), (45, False)), False, start, end, now) == 25 * 60
    assert f(_on((10, True)), False, start, end, start) == 0  # now before the range


def test_fmt_duration():
    assert history.fmt_duration(9000) == "2 h 30 min"
    assert history.fmt_duration(59) == "0 h 00 min"
    assert history.fmt_duration(3599) == "0 h 59 min"
    assert history.fmt_duration(3600) == "1 h 00 min"
    assert history.fmt_duration(0) == "0 h 00 min"
    assert history.fmt_duration(100 * 3600 + 60) == "100 h 01 min"


def _day():
    return _range("2026-11-10")


def test_report_gives_samples_min_avg_max_by_sensor_id(db_session):
    start, end = _day()
    _add_values(db_session, 1, [(start + timedelta(minutes=i), v) for i, v in enumerate((10.0, 20.0, 30.0))])
    _add_values(db_session, 1, [(start - timedelta(seconds=1), 999.0), (end, 999.0)])  # outside the range
    rep = history.report(db_session, start, end, now=end + H)
    assert rep["sensors"][1]["unit"] == ""  # no unit: nothing is shown
    db_session.get(Sensor, 2).unit = "s"  # a real unit is shown; 'raw' and no unit are not
    db_session.commit()
    rep = history.report(db_session, start, end, now=end + H)
    assert [s["id"] for s in rep["sensors"]] == [1, 2]
    one, two = rep["sensors"][0], rep["sensors"][1]
    assert (one["n"], one["min"], one["avg"], one["max"]) == (3, "10", "20", "30")
    assert (two["n"], two["min"], two["avg"], two["max"]) == (0, "—", "—", "—")
    assert one["unit"] == "" and two["unit"] == "s"  # 'raw' is not a unit worth showing


def test_report_precision_uses_one_decimal_with_a_comma(db_session):
    start, end = _day()
    _add_values(db_session, 1, [(start + timedelta(minutes=i), v) for i, v in enumerate((10.0, 20.0, 25.0))])
    sensor = history.report(db_session, start, end, now=end + H)["sensors"][0]
    assert (sensor["min"], sensor["avg"], sensor["max"]) == ("10", "18,3", "25")
    _add_values(db_session, 2, [(start + timedelta(minutes=1), 0.25), (start + timedelta(minutes=2), 0.0)])
    assert history.report(db_session, start, end, now=end + H)["sensors"][1]["avg"] == "0,1"  # %.1f of 0.125


def test_report_light_time_per_room(db_session):
    start, end = _day()
    records.add_event(db_session, "light", ts=start - H, room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="board")
    records.add_event(db_session, "light", ts=start + timedelta(minutes=30), room_id=1, payload={"on": False, "reason": "auto:idle"}, source="board")
    records.add_event(db_session, "light", ts=start + 2 * H, room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="board")
    records.add_event(db_session, "light", ts=start + 4 * H + timedelta(minutes=30), room_id=1, payload={"on": False, "reason": "auto:idle"}, source="board")
    records.add_event(db_session, "light", ts=end, room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="board")  # outside
    db_session.commit()
    room = history.report(db_session, start, end, now=end + H)["rooms"][0]
    assert room["seconds"] == 30 * 60 + 9000 and room["text"] == "3 h 00 min"


def test_report_light_time_without_events_and_still_on_clipped_to_now(db_session):
    start, end = _day()
    assert history.report(db_session, start, end, now=end + H)["rooms"][0]["text"] == "0 h 00 min"
    records.add_event(db_session, "light", ts=start + 2 * H, room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="board")
    db_session.commit()
    assert history.report(db_session, start, end, now=start + 5 * H)["rooms"][0]["text"] == "3 h 00 min"
    assert history.report(db_session, start, end, now=end + H)["rooms"][0]["text"] == "22 h 00 min"


def test_report_counts_alerts_by_type_and_status_in_a_fixed_order(db_session):
    start, end = _day()
    assert [(a["type"], a["total"]) for a in history.report(db_session, start, end, now=end)["alerts"]] == [
        ("device_offline", 0),
        ("out_of_range", 0),
        ("sensor_stale", 0),
    ]
    ts = start + H
    rows = [
        ("device_offline", "open", None),
        ("device_offline", "resolved", None),
        ("device_offline", "resolved", None),
        ("out_of_range", "acknowledged", 1),
        ("sensor_stale", "resolved", 2),
    ]
    for typ, status, sensor_id in rows:
        db_session.add(Alert(ts=ts, type=typ, room_id=None, sensor_id=sensor_id, message="x", status=status, source="board"))
    db_session.add(Alert(ts=end, type="device_offline", message="x", status="resolved", source="board"))  # outside
    db_session.commit()
    got = {a["type"]: (a["open"], a["acknowledged"], a["resolved"], a["total"]) for a in history.report(db_session, start, end, now=end)["alerts"]}
    assert got == {"device_offline": (1, 0, 2, 3), "out_of_range": (0, 1, 0, 1), "sensor_stale": (0, 0, 1, 1)}
    assert [a["text"] for a in history.report(db_session, start, end, now=end)["alerts"]][0] == "Dispositivo desconectado"


def test_report_twice_is_identical(db_session):
    start, end = _day()
    demo_history.write(db_session, demo_history.generate(control.build_device_config(db_session), end - H, hours=6))
    _add_values(db_session, 1, [(start + timedelta(minutes=i), float(i)) for i in range(20)])
    one = history.report(db_session, start - timedelta(days=1), end, now=end + H)
    two = history.report(db_session, start - timedelta(days=1), end, now=end + H)
    assert one == two
    counts_before = [_count(db_session, m) for m in (Reading, Event, Alert)]
    history.report(db_session, start, end, now=end)
    assert [_count(db_session, m) for m in (Reading, Event, Alert)] == counts_before


def test_report_flags_simulated_rows_only_when_the_range_has_them(db_session):
    start, end = _day()
    _add_values(db_session, 1, [(start + H, 1.0)])
    assert history.report(db_session, start, end, now=end)["has_sim"] is False
    records.add_event(db_session, "light", ts=start + 2 * H, room_id=1, payload={"on": True, "reason": "auto:trigger"}, source="demo")
    db_session.commit()
    assert history.report(db_session, start, end, now=end)["has_sim"] is True
    other_start, other_end = _range("2026-11-12")
    assert history.report(db_session, other_start, other_end, now=other_end)["has_sim"] is False


def test_report_page_shows_the_tables_the_banner_and_the_print_controls(logged_client, db_session):
    start, _ = _day()
    _add_values(db_session, 1, [(start + H, 10.0), (start + 2 * H, 20.0)], source="sim")
    page = logged_client.get("/reporte?desde=2026-11-10&hasta=2026-11-10").text
    assert "Reporte de la Casa Domótica" in page
    assert "Incluye datos simulados (simulador o historial de demostración)" in page
    assert "Generado el" in page and "por demo" in page
    for heading in ("Sensores", "Luces", "Alertas"):
        assert "<h2>%s</h2>" % heading in page
    assert 'class="no-print"' in page and "Imprimir o guardar como PDF" in page and "window.print()" in page
    assert "<td>Luminosidad</td>" in page and "0 h 00 min" in page and "Dispositivo desconectado" in page
    quiet = logged_client.get("/reporte?desde=2026-11-12&hasta=2026-11-12").text
    assert "Incluye datos simulados" not in quiet


def test_print_stylesheet_hides_navigation_forms_and_buttons():
    css = (history.__file__.rsplit("/", 1)[0] + "/static/app.css")
    text = open(css, encoding="utf-8").read()
    block = text[text.index("@media print"):]
    assert ".nav" in block and "form" in block and ".no-print" in block and "display: none" in block


# ------------------------------------------------------------------ concurrency backstop (RPT-03)

def test_concurrent_reports_match_the_serial_one_while_syncs_run(db_url, db_session):
    start, end = _range("2026-11-05")
    now_fixed = end + 24 * H
    config = control.build_device_config(db_session)
    demo_history.write(db_session, demo_history.generate(config, end, hours=24))
    _add_values(db_session, 1, [(start + timedelta(minutes=i), float(i % 7)) for i in range(60)])
    serial = history.report(db_session, start, end, now=now_fixed)
    db_session.rollback()

    engine = make_engine(db_url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    errors, results = [], []
    go = threading.Barrier(5)

    def run_report():
        try:
            go.wait(timeout=10)
            with sessions() as s:
                for _ in range(3):
                    results.append(history.report(s, start, end, now=now_fixed))
        except Exception as exc:  # noqa: BLE001 - the test reports it below
            errors.append(exc)

    def run_syncs():
        try:
            go.wait(timeout=10)
            with sessions() as s:
                device = control.authenticate_device(s, "casa-sala", TEST_TOKEN)
                for i in range(15):
                    body = SyncRequest.model_validate(
                        {
                            "device_id": "casa-sala",
                            "config_version": 1,
                            "sim": True,
                            "readings": [{"sensor_id": 1, "value": float(i), "age_ms": 0}],
                            "lights": [{"room_id": 1, "on": i % 2 == 0, "reason": "auto:trigger"}],
                        }
                    )
                    control.record_sync(s, device, body, datetime.now(UTC))
                    s.commit()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run_report) for _ in range(4)] + [threading.Thread(target=run_syncs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    engine.dispose()
    assert not errors, errors
    assert len(results) == 12 and all(r == serial for r in results)
    db_session.rollback()
    assert _count(db_session, Reading, "sim") >= 1  # the syncs really ran
