import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]

# Secrets (database URLs) come from the git-ignored env file at the repo root.
load_dotenv(ROOT / ".env")

from backend.app.db import make_engine  # noqa: E402  (after load_dotenv on purpose)
from backend.app.models import Base  # noqa: E402
from backend.app.seed import load_config, seed  # noqa: E402

SUITE_LOCK_KEY = 7220201  # pg_advisory_lock key: one pytest run at a time owns casa_test
TEST_TOKEN = "test-token"
TEST_SECRET_KEY = "test-secret-key-0123456789abcdefghijklmn"  # 40 chars: fixed, test only


def assert_test_database(url, main_url):
    """Refuse to drop tables anywhere but a *_test database different from the main one."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise ValueError("la base de datos de pruebas debe terminar en _test")
    main_name = make_url(main_url).database if main_url else None
    if main_name and name == main_name:
        raise ValueError("la base de datos de pruebas no puede ser la de la aplicación")


def test_db_url():
    """The guarded test URL; a missing TEST_DATABASE_URL fails the run instead of skipping."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Falta TEST_DATABASE_URL: defínelo en .env (ver .env.example)")
    assert_test_database(url, os.environ.get("DATABASE_URL", ""))
    return url


def reset_and_seed(url):
    engine = make_engine(url)
    try:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with sessionmaker(engine, expire_on_commit=False)() as session:
            seed(session, load_config(), TEST_TOKEN)
    finally:
        engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def _suite_db_lock():
    """Hold an advisory lock on casa_test for the whole run so two pytest runs (parallel
    plan executors) never reset the same database under each other. No-op without a URL."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        yield
        return
    assert_test_database(url, os.environ.get("DATABASE_URL", ""))
    engine = make_engine(url)
    conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    try:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": SUITE_LOCK_KEY})
        yield
    finally:
        try:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": SUITE_LOCK_KEY})
        finally:
            conn.close()
            engine.dispose()


@pytest.fixture
def db_url():
    url = test_db_url()
    reset_and_seed(url)
    return url


@pytest.fixture
def db_session(db_url):
    engine = make_engine(db_url)
    with sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    engine.dispose()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    if ip.startswith("127."):
        return None
    return ip


def _run_backend(extra_env):
    """Start a real uvicorn server on the guarded test database; yields (host, port)."""
    url = test_db_url()
    reset_and_seed(url)
    port = free_port()
    env = dict(os.environ, DATABASE_URL=url, DEVICE_TOKEN=TEST_TOKEN, SECRET_KEY=TEST_SECRET_KEY, **extra_env)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 10
    up = False
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            up = True
            break
        except OSError:
            time.sleep(0.1)
    if not up:
        proc.terminate()
        raise RuntimeError("backend did not start")
    yield ("127.0.0.1", port)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="module")
def backend_server():
    """The server with the offline watchdog off, so rows only change when a test changes them."""
    yield from _run_backend({"ALERT_WATCHDOG": "0"})


@pytest.fixture(scope="module")
def watchdog_server():
    """The server as it runs for real: the offline watchdog is on."""
    yield from _run_backend({"ALERT_WATCHDOG": "1"})


@pytest.fixture
def client(db_url, monkeypatch):
    """TestClient on the seeded test database; redirects are NOT followed so tests see the 303."""
    from fastapi.testclient import TestClient

    from backend.app.main import app

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ALERT_WATCHDOG", "0")
    with TestClient(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def logged_client(client):
    """The client with a registered and logged-in user `demo`."""
    r = client.post("/register", data={"username": "demo", "password": "demo-password", "password2": "demo-password"})
    assert r.status_code == 303
    return client
