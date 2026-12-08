"""Día / Noche badge for the twilight sensor (the subject of a room's `<` require rule).

The threshold and hysteresis are always read from the seeded rule, never hardcoded.
"""
from datetime import datetime, timezone

from sqlalchemy import select

from backend.app.models import Rule, Sensor
from backend.app.reasons import DAY, NIGHT, day_night, in_day_night_band
from backend.app.web import build_view

RULE = {"op": "<", "threshold": 1000.0, "hysteresis": 200.0}  # band 1000 .. 1200


# ------------------------------------------------------------------ the pure decision

def test_below_threshold_is_noche():
    assert day_night(999, RULE) == NIGHT
    assert day_night(999, RULE, prev=DAY) == NIGHT


def test_at_or_above_threshold_plus_hysteresis_is_dia():
    assert day_night(1200, RULE) == DAY
    assert day_night(5000, RULE, prev=NIGHT) == DAY


def test_inside_the_band_keeps_the_previous_label():
    assert day_night(1100, RULE, prev=NIGHT) == NIGHT
    assert day_night(1100, RULE, prev=DAY) == DAY
    assert in_day_night_band(1100, RULE)
    assert not in_day_night_band(999, RULE) and not in_day_night_band(1200, RULE)


def test_inside_the_band_with_no_previous_compares_to_the_threshold_only():
    assert day_night(1000, RULE) == DAY  # not < threshold
    assert day_night(1100, RULE) == DAY


def test_no_reading_has_no_label():
    assert day_night(None, RULE) is None
    assert day_night(None, RULE, prev=NIGHT) is None
    assert in_day_night_band(None, RULE) is False


def test_hysteresis_may_be_missing():
    rule = {"op": "<", "threshold": 10.0, "hysteresis": None}
    assert day_night(9, rule) == NIGHT and day_night(10, rule) == DAY


# ------------------------------------------------------------------ view, stream payload, pages

def _lum_rule(session):
    return session.scalar(select(Rule).where(Rule.role == "require", Rule.op == "<"))


def _set_value(session, sensor_id, value):
    s = session.get(Sensor, sensor_id)
    s.last_value, s.last_at = value, datetime.now(timezone.utc)
    session.commit()


def _badge(view, sensor_id):
    return next(s for s in view["sensors"] if s["id"] == sensor_id)["day_night"]


def test_view_carries_the_label_only_for_the_rule_subject(db_session):
    rule = _lum_rule(db_session)
    t, h = float(rule.threshold), float(rule.hysteresis or 0)
    _set_value(db_session, rule.sensor_id, t - 1)
    view = build_view(db_session)
    assert _badge(view, rule.sensor_id) == {"text": NIGHT, "hold": False}
    others = [s for s in view["sensors"] if s["id"] != rule.sensor_id]
    assert others and all(s["day_night"] is None for s in others)
    _set_value(db_session, rule.sensor_id, t + h + 1)
    assert _badge(build_view(db_session), rule.sensor_id) == {"text": DAY, "hold": False}
    _set_value(db_session, rule.sensor_id, t + h / 2 + 0.5 if h else t)
    band = _badge(build_view(db_session), rule.sensor_id)
    assert band["hold"] is bool(h) and band["text"] == DAY


def test_view_without_reading_has_an_empty_badge(db_session):
    rule = _lum_rule(db_session)
    assert _badge(build_view(db_session), rule.sensor_id) == {"text": None, "hold": False}


def test_stream_state_payload_carries_it(logged_client, db_session):
    rule = _lum_rule(db_session)
    _set_value(db_session, rule.sensor_id, float(rule.threshold) - 1)
    data = logged_client.get("/api/state").json()
    sensor = next(s for s in data["sensors"] if s["id"] == rule.sensor_id)
    assert sensor["day_night"] == {"text": NIGHT, "hold": False}


def test_dashboard_html_shows_noche_and_dia(logged_client, db_session):
    rule = _lum_rule(db_session)
    t, h = float(rule.threshold), float(rule.hysteresis or 0)
    _set_value(db_session, rule.sensor_id, t - 1)
    page = logged_client.get("/").text
    assert 'id="sensor-%d-daynight"' % rule.sensor_id in page and NIGHT in page
    _set_value(db_session, rule.sensor_id, t + h + 1)
    page = logged_client.get("/").text
    assert 'id="sensor-%d-daynight"' % rule.sensor_id in page and ">%s<" % DAY in page and ">%s<" % NIGHT not in page


def test_dashboard_badge_is_hidden_without_a_reading(logged_client, db_session):
    rule = _lum_rule(db_session)
    page = logged_client.get("/").text
    assert 'id="sensor-%d-daynight"' % rule.sensor_id in page and " hidden>" in page


def test_sensors_page_shows_the_badge_too(logged_client, db_session):
    rule = _lum_rule(db_session)
    _set_value(db_session, rule.sensor_id, float(rule.threshold) - 1)
    page = logged_client.get("/sensores").text
    assert 'id="sensor-%d-daynight"' % rule.sensor_id in page and ">%s<" % NIGHT in page


def test_changing_the_threshold_changes_the_label(logged_client, db_session):
    rule = _lum_rule(db_session)
    _set_value(db_session, rule.sensor_id, float(rule.threshold) + 100)
    assert ">%s<" % DAY in logged_client.get("/").text
    r = logged_client.post(
        "/rooms/%d/rules/%d" % (rule.room_id, rule.id),
        data={"sensor_id": str(rule.sensor_id), "op": "<", "threshold": str(int(rule.threshold) + 5000), "hysteresis": "0"},
    )
    assert r.status_code == 303
    assert ">%s<" % NIGHT in logged_client.get("/").text


def test_dashboard_script_updates_the_badge():
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "backend" / "app" / "static" / "dashboard.js").read_text(encoding="utf-8")
    assert "-daynight" in js and "day_night" in js
