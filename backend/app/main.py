"""Casa Domótica backend (Phase 1 skeleton): /ping and POST /api/device/sync."""
import asyncio
import contextlib
import logging
import secrets
import socket
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from . import alerts, control, models
from .auth import LoginRequired, templates
from .auth import router as auth_router
from .db import make_engine, make_sessionmaker
from .models import User
from .web import router as web_router

# Secrets live in the git-ignored env file at the repo root; values already in
# the process environment win (load_dotenv does not override by default).
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

log = logging.getLogger("uvicorn.error")


def _utc_iso():
    return datetime.now(timezone.utc).isoformat()


def _primary_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@asynccontextmanager
async def lifespan(app):
    log.info("Casa Domótica escuchando en http://%s:8000", _primary_ip())
    app.state.engine = make_engine()
    app.state.sessions = make_sessionmaker(app.state.engine)
    models.upgrade_schema(app.state.engine)  # adds columns added since the database was created
    watchdog = None
    if alerts.watchdog_enabled(os.environ):  # the offline watchdog runs in the server process
        watchdog = asyncio.create_task(alerts.watchdog(app.state.sessions))
    try:
        yield
    finally:
        if watchdog is not None:
            watchdog.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watchdog
        app.state.engine.dispose()


def _secret_key():
    """SECRET_KEY from the environment (at least 32 characters, not the placeholder), else a
    random per-process key: sessions then end when the server restarts."""
    key = os.environ.get("SECRET_KEY", "")
    if len(key) >= 32 and key != "CHANGE-ME":
        return key
    log.warning("SECRET_KEY no está definido o es corto: las sesiones terminan al reiniciar el servidor")
    return secrets.token_urlsafe(32)


# No public pages besides login and registration (AUTH-04): generated docs are off.
app = FastAPI(title="Casa Domótica", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=_secret_key(),
    session_cookie="casa_session",
    same_site="lax",
    https_only=False,  # the demo runs on plain HTTP over the phone hotspot
    max_age=12 * 3600,
)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")
app.include_router(auth_router)
app.include_router(web_router)


@app.exception_handler(LoginRequired)
async def _login_required(request: Request, exc: LoginRequired):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "no autenticado"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


MSG_INVALID = "Datos no válidos: revisa el formulario e inténtalo de nuevo."
MSG_NOT_FOUND = "Página no encontrada"
MSG_METHOD = "Esa acción no está disponible en esta página"


def _error_page(request, message, status):
    """The Spanish error page. It shows only fixed text, never what the request carried."""
    user = None
    user_id = request.session.get("user_id") if "session" in request.scope else None
    if user_id is not None:
        with request.app.state.sessions() as session:
            user = session.get(User, user_id)
    return templates.TemplateResponse(request, "error.html", {"user": user, "message": message}, status_code=status)


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError):
    path = request.url.path
    if path == "/api/device/sync":  # the device contract keeps FastAPI's own 422 JSON
        return await request_validation_exception_handler(request, exc)
    if path.startswith("/api/"):
        return JSONResponse({"detail": "datos no válidos"}, status_code=400)
    return await asyncio.to_thread(_error_page, request, MSG_INVALID, 400)


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/") or exc.status_code not in (404, 405):
        return await http_exception_handler(request, exc)
    message = MSG_NOT_FOUND if exc.status_code == 404 else MSG_METHOD
    return await asyncio.to_thread(_error_page, request, message, exc.status_code)


class Reading(BaseModel):
    sensor_id: int
    value: float | None
    age_ms: int = 0


class LightState(BaseModel):
    room_id: int
    on: bool
    reason: str = Field(max_length=32)


class DeviceEvent(BaseModel):
    type: str = Field(max_length=32)
    age_ms: int = 0


class Diag(BaseModel):
    ticks: int = 0
    max_gap_ms: int = 0
    net_ok: int = 0
    net_fail: int = 0
    hc_fails: int = 0
    mem_free: int = -1


class SyncRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=32)
    config_version: int = Field(ge=0)
    uptime_ms: int = 0
    heap_free: int = -1
    readings: list[Reading] = Field(default_factory=list, max_length=32)
    lights: list[LightState] = Field(default_factory=list, max_length=16)
    events: list[DeviceEvent] = Field(default_factory=list, max_length=16)
    diag: Diag | None = None
    sim: bool = False  # only the simulator sends true (DEV-05)


class SyncResponse(BaseModel):
    server_time: str
    config_version: int
    config: dict | None = None


@app.get("/ping")
def ping(dev: str | None = None, up: int | None = None):
    # dev / up are ignored here; they show up in the access log as cold-boot evidence.
    return {"ok": True, "t": _utc_iso()}


@app.post("/api/device/sync", response_model=SyncResponse, response_model_exclude_unset=True)
def device_sync(request: Request, body: SyncRequest, x_device_token: str | None = Header(default=None)):
    with request.app.state.sessions() as session:
        device = control.authenticate_device(session, body.device_id, x_device_token)
        if device is None:
            raise HTTPException(status_code=401, detail="unauthorized")
        control.record_sync(session, device, body, datetime.now(timezone.utc))
        version = control.get_config_version(session)
        # The document goes out whenever the versions differ (older or newer), never a patch.
        config = control.build_device_config(session) if body.config_version != version else None
        session.commit()
    diag = body.diag.model_dump_json() if body.diag is not None else "{}"
    log.info("sync device=%s v=%d up=%d diag=%s", body.device_id, body.config_version, body.uptime_ms, diag)
    if config is None:
        return SyncResponse(server_time=_utc_iso(), config_version=version)
    return SyncResponse(server_time=_utc_iso(), config_version=version, config=config)
