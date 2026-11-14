"""Casa Domótica backend (Phase 1 skeleton): /ping and POST /api/device/sync."""
import logging
import os
import secrets
import socket
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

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
    if not os.environ.get("DEVICE_TOKEN", ""):
        log.warning("DEVICE_TOKEN no está definido: /api/device/sync responderá 401 siempre")
    yield


app = FastAPI(title="Casa Domótica", lifespan=lifespan)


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


class SyncResponse(BaseModel):
    server_time: str
    config_version: int
    config: dict | None = None


def _token_valid(given, expected):
    """Fail closed: an unset server token or a missing header never validates."""
    if not expected or given is None:
        return False
    return secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


@app.get("/ping")
def ping(dev: str | None = None, up: int | None = None):
    # dev / up are ignored here; they show up in the access log as cold-boot evidence.
    return {"ok": True, "t": _utc_iso()}


@app.post("/api/device/sync", response_model=SyncResponse, response_model_exclude_none=True)
def device_sync(body: SyncRequest, x_device_token: str | None = Header(default=None)):
    if not _token_valid(x_device_token, os.environ.get("DEVICE_TOKEN", "")):
        raise HTTPException(status_code=401, detail="unauthorized")
    diag = body.diag.model_dump_json() if body.diag is not None else "{}"
    log.info("sync device=%s v=%d up=%d diag=%s", body.device_id, body.config_version, body.uptime_ms, diag)
    # No config document is held in this phase: answer with the device's own version
    # ("versions match, no config sent").
    return SyncResponse(server_time=_utc_iso(), config_version=body.config_version)
