"""The house page, its JSON state, the live stream and the control forms, all behind the login."""
import asyncio
import json
import logging
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sse_starlette.sse import EventSourceResponse
from sqlalchemy import select

from . import alerts, control, history, records
from .auth import LoginRequired, get_db, require_user, templates
from .models import Room, Sensor, User
from .reasons import OP_TEXT, day_night, fmt_num, in_day_night_band, reason_text

log = logging.getLogger("uvicorn.error")

router = APIRouter()

# Used by _room.html: the comparison choices and numbers shown with a decimal comma.
templates.env.globals["OPS"] = control.OPS
templates.env.globals["OP_TEXT"] = OP_TEXT
templates.env.filters["num_input"] = lambda v: fmt_num(v, precise=True)

STREAM_INTERVAL_S = 1.0
# Reachable without a session; everything else needs the login (AUTH-04). /static is a mount.
PUBLIC_PATHS = {"/login", "/register", "/ping", "/api/device/sync"}

MSG_ROOM = "Habitación no encontrada"
MSG_RULE = "Regla no encontrada"
MSG_ON = "Valor no válido: usa Encender o Apagar"
MSG_SENSOR = "Sensor no encontrado"


def build_view(session, now=None):
    """control.snapshot plus the Spanish texts the page and the stream show."""
    view = control.snapshot(session, now)
    dev = view["device"]
    if not dev["online"]:
        dev["badge_text"] = "sin señal"
    elif dev["source"] == "sim":
        dev["badge_text"] = "en línea (simulador)"
    else:
        dev["badge_text"] = "en línea"
    dev["age_text"] = "sin señal todavía" if dev["age_s"] is None else "última señal hace %d s" % dev["age_s"]

    sensors_by_id = {s["id"]: s for s in view["sensors"]}
    for s in view["sensors"]:
        text = fmt_num(s["value"])
        if s["value"] is not None and s["unit"] and s["unit"] != "raw":
            text += " " + s["unit"]
        s["value_text"] = text
    # The twilight sensor is the subject of a room's `<` require rule: read it from the rule.
    twilight = {}
    for r in view["rooms"]:
        for rule in r["rules"]:
            if rule["role"] == "require" and rule["op"] == "<":
                twilight.setdefault(rule["sensor_id"], rule)
    for s in view["sensors"]:
        rule = twilight.get(s["id"])
        # text: threshold-only label (no previous state on the server); hold: the value sits in
        # the hysteresis band, so the page keeps the label it already shows.
        s["day_night"] = None if rule is None else {
            "text": day_night(s["value"], rule),
            "hold": in_day_night_band(s["value"], rule),
        }
    for r in view["rooms"]:
        r["mode_text"] = "Auto" if r["mode"] == "auto" else "Manual"
        # Only what the device reported: never the configured mode or manual_on.
        r["light_text"] = "Sin datos" if r["light_on"] is None else ("Encendida" if r["light_on"] else "Apagada")
        r["reason_text"] = reason_text(r, sensors_by_id)
    return view


def _strip(item, keys):
    return {k: v for k, v in item.items() if k not in keys}


def diff_view(prev, cur):
    """What changed between two views: the device block always, rooms and sensors only when
    something other than a ticking age changed."""
    prev_rooms = {r["id"]: _strip(r, ("light_age_s",)) for r in prev["rooms"]}
    prev_sensors = {s["id"]: _strip(s, ("age_s",)) for s in prev["sensors"]}
    rooms = [r for r in cur["rooms"] if prev_rooms.get(r["id"]) != _strip(r, ("light_age_s",))]
    sensors = [s for s in cur["sensors"] if prev_sensors.get(s["id"]) != _strip(s, ("age_s",))]
    return {"server_time": cur["server_time"], "device": cur["device"], "rooms": rooms, "sensors": sensors}


async def live_events(load, interval_s=STREAM_INTERVAL_S):
    """One full snapshot, then one delta per interval. Each tick loads the view in a thread."""
    prev = await asyncio.to_thread(load)
    yield {"event": "snapshot", "data": json.dumps(prev, ensure_ascii=False)}
    while True:
        await asyncio.sleep(interval_s)
        try:
            cur = await asyncio.to_thread(load)
        except Exception:  # a failed query must not end the stream; the next tick retries
            log.exception("no se pudo leer el estado para el flujo en vivo")
            continue
        yield {"event": "delta", "data": json.dumps(diff_view(prev, cur), ensure_ascii=False)}
        prev = cur


def stream_user(request: Request):
    """Login check for the stream that does not keep a database session open while it streams."""
    user_id = request.session.get("user_id")
    if user_id is None:
        raise LoginRequired()
    with request.app.state.sessions() as session:
        if session.get(User, user_id) is None:
            raise LoginRequired()


def _hx(request):
    return request.headers.get("HX-Request") == "true"


def _room_sensors(view, room_id):
    return [s for s in view["sensors"] if s["room_id"] == room_id]


def _error(request, session, room_id, message, status):
    """A refused request: the card with the Spanish error for htmx, the page otherwise."""
    view = build_view(session)
    room = next((r for r in view["rooms"] if r["id"] == room_id), None)
    if _hx(request):
        if room is None:
            return HTMLResponse('<p class="error" role="alert">%s</p>' % message, status_code=status)
        ctx = {"room": room, "sensors": _room_sensors(view, room_id), "errors": {room_id: message}}
        return templates.TemplateResponse(request, "_room.html", ctx)
    errors = {room_id: message} if room is not None else {}
    ctx = {
        "user": _current(request),
        "view": view,
        "events": records.recent_events(session),
        "errors": errors,
        "page_error": None if room else message,
    }
    return templates.TemplateResponse(request, "dashboard.html", ctx, status_code=status)


def _current(request):
    with request.app.state.sessions() as session:
        return session.get(User, request.session.get("user_id"))


def _done(request, session, room_id):
    if not _hx(request):
        return RedirectResponse("/", status_code=303)
    view = build_view(session)
    room = next(r for r in view["rooms"] if r["id"] == room_id)
    return templates.TemplateResponse(
        request, "_room.html", {"room": room, "sensors": _room_sensors(view, room_id), "errors": {}}
    )


def _apply(request, session, room_id, call):
    try:
        call()
    except control.RoomNotFound:
        return _error(request, session, room_id, MSG_ROOM, 404)
    except control.RuleNotFound:
        return _error(request, session, room_id, MSG_RULE, 404)
    except ValueError as e:
        return _error(request, session, room_id, str(e), 400)
    return _done(request, session, room_id)


@router.get("/", response_class=HTMLResponse)
def house(request: Request, user=Depends(require_user), session=Depends(get_db)):
    ctx = {
        "user": user,
        "view": build_view(session),
        "events": records.recent_events(session),
        "errors": {},
        "page_error": None,
    }
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@router.get("/api/actividad", response_class=HTMLResponse)
def activity(request: Request, user=Depends(require_user), session=Depends(get_db)):
    return templates.TemplateResponse(request, "_timeline.html", {"events": records.recent_events(session)})


MSG_ALERT = "Alerta no encontrada"
ESTADO_OPTIONS = (
    ("activas", "Activas"),
    ("abiertas", "Abiertas"),
    ("reconocidas", "Reconocidas"),
    ("resueltas", "Resueltas"),
    ("todas", "Todas"),
)
ALERTS_PER_PAGE = 50


def _page_number(text):
    try:
        return max(1, int(text))
    except (TypeError, ValueError):
        return 1


def _alert_page(request, session, user, estado, pagina=1, error=None, status=200):
    """The alert list for one status filter; on a refused request the Spanish error is shown above it."""
    rows = []
    if estado in alerts.STATUS_FILTERS:
        rows = alerts.alert_rows(session, alerts.list_alerts(session, estado, pagina, ALERTS_PER_PAGE))
    ctx = {
        "user": user,
        "alerts": rows,
        "estado": estado if estado in alerts.STATUS_FILTERS else "activas",
        "options": ESTADO_OPTIONS,
        "pagina": pagina,
        "has_next": len(rows) == ALERTS_PER_PAGE,
        "error": error,
    }
    return templates.TemplateResponse(request, "alerts.html", ctx, status_code=status)


@router.get("/alertas", response_class=HTMLResponse)
def alert_page(
    request: Request, estado: str = "activas", pagina: str = "1", user=Depends(require_user), session=Depends(get_db)
):
    if estado not in alerts.STATUS_FILTERS:
        return _alert_page(request, session, user, estado, error="Estado no válido", status=400)
    return _alert_page(request, session, user, estado, _page_number(pagina))


@router.post("/alertas/{alert_id}/reconocer")
def alert_acknowledge(
    request: Request,
    alert_id: int,
    estado: str = Form("activas"),
    user=Depends(require_user),
    session=Depends(get_db),
):
    estado = estado if estado in alerts.STATUS_FILTERS else "activas"
    try:
        alerts.acknowledge(session, alert_id, user.id, datetime.now(timezone.utc))
    except alerts.AlertNotFound:
        return _alert_page(request, session, user, estado, error=MSG_ALERT, status=404)
    except ValueError as e:
        return _alert_page(request, session, user, estado, error=str(e), status=400)
    return RedirectResponse("/alertas?estado=%s" % quote(estado), status_code=303)


@router.get("/api/state")
def state(user=Depends(require_user), session=Depends(get_db)):
    return build_view(session)


@router.get("/api/stream", dependencies=[Depends(stream_user)])
def stream(request: Request):
    sessions = request.app.state.sessions

    def load():
        with sessions() as session:
            return build_view(session)

    return EventSourceResponse(live_events(load), ping=15)


@router.post("/rooms/{room_id}/mode")
def room_mode(
    request: Request, room_id: int, mode: str = Form(""), user=Depends(require_user), session=Depends(get_db)
):
    return _apply(request, session, room_id, lambda: control.set_room_mode(session, room_id, mode, user_id=user.id))


@router.post("/rooms/{room_id}/manual")
def room_manual(
    request: Request, room_id: int, on: str = Form(""), user=Depends(require_user), session=Depends(get_db)
):
    def call():
        if on not in ("0", "1"):
            if session.get(control.Room, room_id) is None:
                raise control.RoomNotFound(room_id)
            raise ValueError(MSG_ON)
        control.set_manual_on(session, room_id, on == "1", user_id=user.id)

    return _apply(request, session, room_id, call)


@router.post("/rooms/{room_id}/rules/{rule_id}")
def room_rule(
    request: Request,
    room_id: int,
    rule_id: int,
    sensor_id: str = Form(""),
    op: str = Form(""),
    threshold: str = Form(""),
    hysteresis: str = Form(""),
    user=Depends(require_user),
    session=Depends(get_db),
):
    return _apply(
        request, session, room_id,
        lambda: control.update_rule(
            session, room_id, rule_id, sensor_id, op, threshold, hysteresis, user_id=user.id
        ),
    )


# ------------------------------------------------------------------ sensor editor (CTRL-04)

def _num_text(value):
    """A stored bound as input text: every digit, decimal comma, empty for no limit."""
    return "" if value is None else fmt_num(value, precise=True)


def _sensor_page(request, session, user, ok=None, errors=None, typed=None, page_error=None, status=200):
    """The editor: one card per sensor with its live value and a form. `typed` holds the text the
    user sent for the sensors whose save was refused, so the inputs keep it."""
    view = build_view(session)
    stored = {s.id: s for s in session.scalars(select(Sensor).order_by(Sensor.id))}
    forms = {}
    for s in view["sensors"]:
        row = stored[s["id"]]
        forms[s["id"]] = {
            "name": row.name,
            "room_id": "" if row.room_id is None else str(row.room_id),
            "unit": row.unit or "",
            "enabled": row.enabled,
            "valid_min": _num_text(row.valid_min),
            "valid_max": _num_text(row.valid_max),
            "driver": row.driver,
            "pin": row.pin,
        }
        forms[s["id"]].update((typed or {}).get(s["id"], {}))
    ctx = {
        "user": user,
        "view": view,
        "forms": forms,
        "ok": ok,
        "errors": errors or {},
        "page_error": page_error,
    }
    return templates.TemplateResponse(request, "sensors.html", ctx, status_code=status)


@router.get("/sensores", response_class=HTMLResponse)
def sensor_page(request: Request, ok: str = "", user=Depends(require_user), session=Depends(get_db)):
    return _sensor_page(request, session, user, ok=ok)


@router.post("/sensores/{sensor_id}")
def sensor_save(
    request: Request,
    sensor_id: int,
    name: str = Form(""),
    room_id: str = Form(""),
    unit: str = Form(""),
    valid_min: str = Form(""),
    valid_max: str = Form(""),
    enabled: str = Form(""),
    user=Depends(require_user),
    session=Depends(get_db),
):
    is_on = enabled in ("1", "on")
    try:
        control.update_sensor(
            session, sensor_id, name, room_id, unit, is_on, valid_min, valid_max, user_id=user.id
        )
    except control.SensorNotFound:
        return _sensor_page(request, session, user, page_error=MSG_SENSOR, status=404)
    except ValueError as e:
        typed = {
            sensor_id: {
                "name": name,
                "room_id": room_id,
                "unit": unit,
                "enabled": is_on,
                "valid_min": valid_min,
                "valid_max": valid_max,
            }
        }
        return _sensor_page(request, session, user, errors={sensor_id: str(e)}, typed=typed, status=400)
    return RedirectResponse("/sensores?ok=%d" % sensor_id, status_code=303)


# ------------------------------------------------------------------ global parameters (CTRL-05)

def _settings_page(request, user, session, ok=None, error=None, typed=None, status=200):
    current = control.get_settings(session)
    values = {"sync_ms": str(current["sync_ms"]), "offline_timeout_s": str(current["offline_timeout_s"])}
    values.update(typed or {})
    ctx = {
        "user": user,
        "values": values,
        "ok": ok,
        "error": error,
        "limits": {
            "sync_min": control.SYNC_MS_MIN,
            "sync_max": control.SYNC_MS_MAX,
            "off_min": control.OFFLINE_S_MIN,
            "off_max": control.OFFLINE_S_MAX,
        },
    }
    return templates.TemplateResponse(request, "settings.html", ctx, status_code=status)


@router.get("/ajustes", response_class=HTMLResponse)
def settings_page(request: Request, ok: str = "", user=Depends(require_user), session=Depends(get_db)):
    return _settings_page(request, user, session, ok=ok == "1")


@router.post("/ajustes")
def settings_save(
    request: Request,
    sync_ms: str = Form(""),
    offline_timeout_s: str = Form(""),
    user=Depends(require_user),
    session=Depends(get_db),
):
    try:
        control.update_settings(session, sync_ms, offline_timeout_s, user_id=user.id)
    except ValueError as e:
        typed = {"sync_ms": sync_ms, "offline_timeout_s": offline_timeout_s}
        return _settings_page(request, user, session, error=str(e), typed=typed, status=400)
    return RedirectResponse("/ajustes?ok=1", status_code=303)


# ------------------------------------------------------------------ history (RPT-01)

HISTORY_KINDS = ("lecturas", "eventos")
MSG_KIND = "Tipo no válido"


def _filter_options(session):
    rooms = [{"id": r.id, "name": r.name} for r in session.scalars(select(Room).order_by(Room.id))]
    sensors = [{"id": s.id, "name": s.name} for s in session.scalars(select(Sensor).order_by(Sensor.id))]
    return rooms, sensors


@router.get("/historial", response_class=HTMLResponse)
def history_page(
    request: Request,
    tipo: str = "lecturas",
    habitacion: str = "",
    sensor: str = "",
    desde: str = "",
    hasta: str = "",
    pagina: str = "1",
    user=Depends(require_user),
    session=Depends(get_db),
):
    rooms, sensors = _filter_options(session)
    form = {"tipo": tipo, "habitacion": habitacion, "sensor": sensor, "desde": desde, "hasta": hasta}
    result, error, pager = None, None, {}
    try:
        if tipo not in HISTORY_KINDS:
            raise ValueError(MSG_KIND)
        start, end, desde_text, hasta_text = history.parse_range(desde, hasta)
        room_id = history.parse_id(habitacion, history.MSG_ROOM)
        sensor_id = history.parse_id(sensor, history.MSG_SENSOR)
        page = history.parse_page(pagina)
        fetch = history.readings_page if tipo == "lecturas" else history.events_page
        result = fetch(session, start, end, room_id=room_id, sensor_id=sensor_id, page=page)
        form = {
            "tipo": tipo,
            "habitacion": "" if room_id is None else str(room_id),
            "sensor": "" if sensor_id is None else str(sensor_id),
            "desde": desde_text,
            "hasta": hasta_text,
        }
        pager = {
            "prev": "/historial?" + urlencode({**form, "pagina": result["page"] - 1}) if result["page"] > 1 else None,
            "next": "/historial?" + urlencode({**form, "pagina": result["page"] + 1})
            if result["page"] < result["pages"]
            else None,
        }
    except ValueError as e:
        error = str(e)
    ctx = {
        "user": user,
        "form": form,
        "rooms": rooms,
        "sensors": sensors,
        "result": result,
        "error": error,
        "pager": pager,
    }
    return templates.TemplateResponse(request, "history.html", ctx, status_code=400 if error else 200)


# ------------------------------------------------------------------ charts and report (RPT-02, RPT-03)

def _day_text(iso_day):
    year, month, day = iso_day.split("-")
    return "%s/%s/%s" % (day, month, year)


def _range_form(desde, hasta):
    """The two date fields as the user typed them, and the Spanish error when they do not parse."""
    try:
        start, end, desde_text, hasta_text = history.parse_range(desde, hasta)
    except ValueError as e:
        return None, {"desde": desde, "hasta": hasta}, str(e)
    return (start, end), {"desde": desde_text, "hasta": hasta_text}, None


@router.get("/graficas", response_class=HTMLResponse)
def charts_page(
    request: Request, desde: str = "", hasta: str = "", user=Depends(require_user), session=Depends(get_db)
):
    span, form, error = _range_form(desde, hasta)
    cards = []
    if span is not None:
        for s in session.scalars(select(Sensor).order_by(Sensor.id)):
            data = history.series(session, s.id, *span)
            payload = {
                "id": s.id,
                "name": s.name,
                "unit": s.unit or "",
                "driver": s.driver,
                "points": data["points"],
                "sim": data["sim"],
            }
            cards.append({"id": s.id, "name": s.name, "unit": s.unit, "count": data["count"], "payload": payload})
    ctx = {"user": user, "form": form, "error": error, "cards": cards}
    return templates.TemplateResponse(request, "charts.html", ctx, status_code=400 if error else 200)


@router.get("/reporte", response_class=HTMLResponse)
def report_page(
    request: Request, desde: str = "", hasta: str = "", user=Depends(require_user), session=Depends(get_db)
):
    span, form, error = _range_form(desde, hasta)
    rep = history.report(session, *span) if span is not None else None
    ctx = {
        "user": user,
        "form": form,
        "error": error,
        "report": rep,
        "range_text": None if span is None else "Del %s al %s" % (_day_text(form["desde"]), _day_text(form["hasta"])),
    }
    return templates.TemplateResponse(request, "report.html", ctx, status_code=400 if error else 200)
