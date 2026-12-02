"""Login in front of the house (AUTH-01..04, QUAL-01, QUAL-02) against the real test database."""
import base64
import json
import logging
import threading
from html.parser import HTMLParser

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app import auth, main
from backend.app.db import make_engine
from backend.app.models import User

PASSWORD = "contraseña-segura"


def _register(client, username="ana", password=PASSWORD, password2=None):
    return client.post(
        "/register",
        data={"username": username, "password": password, "password2": password if password2 is None else password2},
    )


def _count_users(db_url):
    engine = make_engine(db_url)
    try:
        with sessionmaker(engine)() as s:
            return s.scalar(select(func.count()).select_from(User))
    finally:
        engine.dispose()


def test_protected_routes_refuse_anonymous_requests(client):
    r = client.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    r = client.get("/api/state")
    assert r.status_code == 401 and r.json() == {"detail": "no autenticado"}
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_register_logs_in_and_reload_keeps_the_session(client):
    r = _register(client)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert "casa_session=" in cookie and "samesite=lax" in cookie
    page = client.get("/")
    assert page.status_code == 200
    assert "Hola, ana" in page.text and "Cerrar sesión" in page.text
    assert client.get("/").status_code == 200  # reload


def test_session_cookie_holds_only_the_user_id(client):
    _register(client)
    raw = client.cookies.get("casa_session")
    payload = json.loads(base64.b64decode(raw.split(".")[0]))
    assert set(payload) == {"user_id"}


def test_password_is_stored_as_argon2id_hash(client, db_url):
    _register(client)
    engine = make_engine(db_url)
    try:
        with sessionmaker(engine)() as s:
            stored = s.scalar(select(User.password_hash).where(User.username == "ana"))
    finally:
        engine.dispose()
    assert stored.startswith("$argon2id$") and stored != PASSWORD
    assert auth.verify_password(PASSWORD, stored) is True


def test_duplicate_username_is_refused_with_one_row(client, db_url):
    assert _register(client).status_code == 303
    client.post("/logout")
    r = _register(client)
    assert r.status_code == 400 and "Ese nombre de usuario ya existe" in r.text
    assert _count_users(db_url) == 1


def test_concurrent_create_user_ends_with_one_row_and_one_userexists(db_url):
    engine = make_engine(db_url)
    Session = sessionmaker(engine, expire_on_commit=False)
    barrier = threading.Barrier(2)
    results = []

    def work():
        with Session() as s:
            barrier.wait()
            try:
                auth.create_user(s, "carrera", PASSWORD)
                results.append("ok")
            except auth.UserExists:
                results.append("exists")
            except Exception as e:  # an unhandled IntegrityError would land here
                results.append(repr(e))

    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    engine.dispose()
    assert sorted(results) == ["exists", "ok"]
    assert _count_users(db_url) == 1


@pytest.mark.parametrize(
    "fields, message",
    [
        ({"username": "ab"}, "El usuario debe tener entre 3 y 32 caracteres"),
        ({"username": "a" * 33}, "El usuario debe tener entre 3 y 32 caracteres"),
        ({"username": "con espacio"}, "El usuario debe tener entre 3 y 32 caracteres"),
        ({"username": "ñandú"}, "El usuario debe tener entre 3 y 32 caracteres"),
        ({"password": "corta", "password2": "corta"}, "La contraseña debe tener al menos 8 caracteres"),
        ({"password2": "otra-distinta"}, "Las contraseñas no coinciden"),
    ],
)
def test_invalid_registration_is_refused_without_a_row(client, db_url, fields, message):
    data = {"username": "valido", "password": PASSWORD, "password2": PASSWORD}
    data.update(fields)
    r = client.post("/register", data=data)
    assert r.status_code == 400 and message in r.text
    assert "casa_session" not in r.headers.get("set-cookie", "")
    assert _count_users(db_url) == 0


def test_login_error_is_identical_for_unknown_user_and_wrong_password(client, caplog):
    _register(client)
    client.post("/logout")
    caplog.set_level(logging.DEBUG)
    wrong = client.post("/login", data={"username": "ana", "password": "mala-contraseña"})
    unknown = client.post("/login", data={"username": "nadie", "password": "mala-contraseña"})
    assert wrong.status_code == unknown.status_code == 400
    assert "Usuario o contraseña incorrectos" in wrong.text and "Usuario o contraseña incorrectos" in unknown.text
    assert "mala-contraseña" not in wrong.text and "mala-contraseña" not in unknown.text
    assert "casa_session" not in wrong.headers.get("set-cookie", "")
    assert PASSWORD not in caplog.text and "mala-contraseña" not in caplog.text


def test_login_then_logout(client):
    _register(client)
    client.post("/logout")
    assert client.get("/").status_code == 303
    r = client.post("/login", data={"username": "ana", "password": PASSWORD})
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert client.get("/").status_code == 200
    out = client.post("/logout")
    assert out.status_code == 303 and out.headers["location"] == "/login"
    after = client.get("/")
    assert after.status_code == 303 and after.headers["location"] == "/login"


def test_registration_log_never_contains_the_password(client, caplog):
    caplog.set_level(logging.DEBUG)
    _register(client)
    assert PASSWORD not in caplog.text


def test_api_state_returns_the_house_snapshot(logged_client):
    r = logged_client.get("/api/state")
    assert r.status_code == 200
    body = r.json()
    assert set(body) >= {"device", "rooms", "sensors"}
    assert body["rooms"][0]["name"] == "Sala" and len(body["sensors"]) == 3
    assert body["device"]["online"] is False


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lang = None
        self.refs = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        for key in ("href", "src", "action"):
            if key in a:
                self.refs.append(a[key])


def _parse(html):
    p = _Refs()
    p.feed(html)
    return p


def test_pages_are_spanish_and_reference_only_local_paths(client):
    pages = [client.get("/login").text, client.get("/register").text]
    client.post("/register", data={"username": "ana", "password": PASSWORD, "password2": PASSWORD})
    pages.append(client.get("/").text)
    for html in pages:
        p = _parse(html)
        assert p.lang == "es"
        assert p.refs
        for ref in p.refs:
            assert ref.startswith("/") and not ref.startswith("//"), ref
        assert "http://" not in html and "https://" not in html


def test_dashboard_shows_badge_and_light_state(logged_client):
    page = logged_client.get("/").text
    assert "sin señal todavía" in page and "sin señal" in page
    assert "Sala" in page and "Sin datos" in page and "Auto" in page
    assert "Luminosidad" in page


def test_secret_key_rules(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    assert main._secret_key() == "x" * 40
    for bad in ("", "CHANGE-ME", "corta"):
        monkeypatch.setenv("SECRET_KEY", bad)
        a, b = main._secret_key(), main._secret_key()
        assert len(a) >= 32 and a != b and a != bad
