import asyncio
import hashlib
import time

import pytest

from backend.app.control import token_matches
from firmware import httpmini
from tests.conftest import free_port, lan_ip

GOOD = {"X-Device-Token": "test-token"}


def _body(**over):
    b = {"device_id": "casa-sala", "config_version": 1, "uptime_ms": 1234}
    b.update(over)
    return b


def test_ping_ok(backend_server):
    host, port = backend_server
    status, obj = asyncio.run(httpmini.request(host, port, "GET", "/ping?dev=t&up=1"))
    assert status == 200
    assert obj["ok"] is True and "t" in obj


def test_ping_via_lan_ip(backend_server):
    ip = lan_ip()
    if ip is None:
        pytest.skip("no LAN address")
    _, port = backend_server
    status, obj = asyncio.run(httpmini.request(ip, port, "GET", "/ping"))
    assert status == 200 and obj["ok"] is True


def test_sync_ok_same_version_has_no_config(backend_server):
    host, port = backend_server
    status, obj = asyncio.run(
        httpmini.request(host, port, "POST", "/api/device/sync", _body(config_version=1), GOOD)
    )
    assert status == 200
    assert obj["config_version"] == 1
    assert "config" not in obj
    assert "server_time" in obj


def test_sync_wrong_token_401(backend_server):
    host, port = backend_server
    status, _ = asyncio.run(
        httpmini.request(host, port, "POST", "/api/device/sync", _body(), {"X-Device-Token": "nope"})
    )
    assert status == 401


def test_sync_missing_token_401(backend_server):
    host, port = backend_server
    status, _ = asyncio.run(httpmini.request(host, port, "POST", "/api/device/sync", _body()))
    assert status == 401


def test_sync_unknown_device_401(backend_server):
    host, port = backend_server
    status, _ = asyncio.run(
        httpmini.request(host, port, "POST", "/api/device/sync", _body(device_id="otra-placa"), GOOD)
    )
    assert status == 401


def test_sync_bad_body_422(backend_server):
    host, port = backend_server
    status, _ = asyncio.run(
        httpmini.request(host, port, "POST", "/api/device/sync", {"config_version": 1}, GOOD)
    )
    assert status == 422


def test_token_matches_fails_closed():
    digest = hashlib.sha256(b"test-token").hexdigest()
    assert token_matches("test-token", "") is False
    assert token_matches("", digest) is False
    assert token_matches(None, digest) is False
    assert token_matches("test-token", None) is False
    assert token_matches("nope", digest) is False
    assert token_matches("test-token", digest) is True


def test_blackhole_times_out_without_stalling_loop():
    async def main():
        worst = 0.0
        stop = False

        async def ticker():
            nonlocal worst
            last = time.monotonic()
            while not stop:
                await asyncio.sleep(0.01)
                now = time.monotonic()
                worst = max(worst, now - last - 0.01)
                last = now

        t = asyncio.create_task(ticker())
        t0 = time.monotonic()
        try:
            await httpmini.request("10.255.255.1", 8000, "GET", "/ping", timeout_s=1)
        except (TimeoutError, OSError):
            pass
        elapsed = time.monotonic() - t0
        stop = True
        await t
        return elapsed, worst

    elapsed, worst = asyncio.run(main())
    assert elapsed <= 1.5
    assert worst < 0.05


def test_refused_raises_fast():
    port = free_port()
    t0 = time.monotonic()
    with pytest.raises(OSError):
        asyncio.run(httpmini.request("127.0.0.1", port, "GET", "/ping"))
    assert time.monotonic() - t0 < 1


def test_response_cap_raises(backend_server):
    host, port = backend_server
    with pytest.raises(ValueError):
        asyncio.run(httpmini.request(host, port, "GET", "/ping", max_resp=32))
