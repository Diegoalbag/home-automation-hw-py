"""Spanish validation on every form and page (QUAL-03): no English or JSON error ever reaches the browser,
and the device API keeps its JSON 422 contract.
"""
import asyncio
import json
import re
from pathlib import Path

import pytest
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request

from backend.app import main
from tests.conftest import TEST_TOKEN
from tests.test_dashboard import _swept_routes

TEMPLATES = Path(__file__).resolve().parents[1] / "backend" / "app" / "templates"

# POST routes the sweep skips: the device contract (JSON 422) and logout (no form to validate).
EXEMPT = {"/api/device/sync", "/logout"}
# POST routes where an empty form is a valid no-op and may answer 303; none today.
EMPTY_IS_A_NOOP = set()
# What no page may ever show the user.
FORBIDDEN = ("Field required", "value_error", "Unprocessable", "Not Found", "Method Not Allowed")
GARBAGE = {
    "username": "\U0001f4a5" * 3,
    "password": "\U0001f4a5",
    "password2": "x",
    "mode": "\U0001f4a5",
    "on": "\U0001f4a5",
    "sensor_id": "\U0001f4a5",
    "op": "\U0001f4a5",
    "threshold": "\U0001f4a5",
    "hysteresis": "\U0001f4a5",
    "estado": "\U0001f4a5",
    "name": "\U0001f4a5" * 100,
    "room_id": "\U0001f4a5",
    "unit": "\U0001f4a5" * 100,
    "valid_min": "\U0001f4a5",
    "valid_max": "\U0001f4a5",
    "sync_ms": "\U0001f4a5",
    "offline_timeout_s": "\U0001f4a5",
}


def _post_routes():
    return sorted({path for method, path in _swept_routes() if method == "POST" and path not in EXEMPT})


def _post_empty(client, url):
    return client.post(url, content=b"", headers={"content-type": "application/x-www-form-urlencoded"})


def test_login_and_register_with_no_fields_say_why(client):
    r = _post_empty(client, "/login")
    assert r.status_code == 400 and "Escribe el usuario y la contraseña" in r.text and 'class="error"' in r.text
    r = client.post("/login", data={"username": "demo"})
    assert r.status_code == 400 and "Escribe el usuario y la contraseña" in r.text
    r = _post_empty(client, "/register")
    assert r.status_code == 400 and 'class="error"' in r.text
    assert "El usuario debe tener entre 3 y 32 caracteres" in r.text


def test_a_bad_path_value_renders_a_spanish_page_not_json(logged_client):
    r = logged_client.post("/rooms/abc/mode", data={"mode": "auto"})
    assert r.status_code == 400
    assert r.headers["content-type"].startswith("text/html")
    assert "Datos no válidos" in r.text and 'class="error"' in r.text and "Volver a la casa" in r.text
    assert not any(bad in r.text for bad in FORBIDDEN)
    assert logged_client.post("/sensores/abc", data={}).status_code == 400


def test_the_error_page_never_echoes_what_was_submitted(logged_client):
    marker = "MARCA-SECRETA-123"
    r = logged_client.post("/rooms/abc/mode", data={"mode": marker, "password": marker})
    assert r.status_code == 400 and marker not in r.text


def test_unknown_pages_and_wrong_methods_are_spanish(logged_client, client):
    r = logged_client.get("/no-existe")
    assert r.status_code == 404 and "Página no encontrada" in r.text and 'class="error"' in r.text
    r = logged_client.get("/rooms/1/mode")
    assert r.status_code == 405 and "Esa acción no está disponible en esta página" in r.text
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert logged_client.get(path).status_code == 404


def test_the_device_endpoint_keeps_its_json_422(client):
    r = client.post("/api/device/sync", json={"config_version": 1}, headers={"X-Device-Token": TEST_TOKEN})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/json")
    assert isinstance(r.json()["detail"], list)
    assert client.post("/api/device/sync", json={"device_id": "x", "config_version": 1}).status_code == 401


def test_api_paths_keep_json_for_not_found_and_validation_errors(client):
    r = client.get("/api/no-existe")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    scope = {"type": "http", "method": "POST", "path": "/api/otra", "headers": [], "query_string": b""}
    response = asyncio.run(main._validation_error(Request(scope), RequestValidationError([])))
    assert response.status_code == 400 and json.loads(response.body) == {"detail": "datos no válidos"}


@pytest.mark.parametrize("ident", ["1", "999"])
@pytest.mark.parametrize("kind", ["empty", "garbage"])
def test_every_post_form_route_answers_bad_input_in_spanish(logged_client, ident, kind):
    routes = _post_routes()
    assert len(routes) >= 8, routes
    for path in routes:
        url = re.sub(r"\{[^}]+\}", ident, path)
        r = _post_empty(logged_client, url) if kind == "empty" else logged_client.post(url, data=GARBAGE)
        if r.status_code == 303 and path in EMPTY_IS_A_NOOP:
            continue
        assert r.status_code in (400, 404), (url, kind, r.status_code)
        assert 'class="error"' in r.text, (url, kind)
        assert not any(bad in r.text for bad in FORBIDDEN), (url, kind)
        assert r.headers["content-type"].startswith("text/html"), (url, kind)


def test_every_form_tag_in_every_template_has_novalidate():
    forms = 0
    for template in sorted(TEMPLATES.glob("*.html")):
        for tag in re.findall(r"<form\b[^>]*>", template.read_text(encoding="utf-8")):
            forms += 1
            assert "novalidate" in tag, (template.name, tag)
    assert forms >= 10
