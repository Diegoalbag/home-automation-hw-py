"""docs/contract.md is checked against the backend models and the config document (D-10)."""
import json
import re
from pathlib import Path

from backend.app.main import SyncRequest, SyncResponse
from shared import engine

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = (ROOT / "docs" / "contract.md").read_text(encoding="utf-8")


def _blocks(info):
    pattern = r"^```" + re.escape(info) + r"\n(.*?)^```"
    return [json.loads(m) for m in re.findall(pattern, CONTRACT, re.S | re.M)]


def _config():
    return json.loads((ROOT / "shared" / "sala_config.json").read_text(encoding="utf-8"))


def _keyset(obj, prefix=""):
    """Recursive key paths; lists contribute the union of their items' paths."""
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(prefix + k)
            out |= _keyset(v, prefix + k + ".")
    elif isinstance(obj, list):
        for item in obj:
            out |= _keyset(item, prefix + "[].")
    return out


def _all_keys(obj):
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            out |= _all_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            out |= _all_keys(item)
    return out


def test_request_examples_validate():
    blocks = _blocks("json request")
    assert len(blocks) >= 1
    for b in blocks:
        SyncRequest.model_validate(b)


def test_response_examples_validate():
    blocks = _blocks("json response")
    assert len(blocks) >= 2
    for b in blocks:
        SyncResponse.model_validate(b)
    assert any("config" not in b for b in blocks)
    assert any("config" in b for b in blocks)


def test_response_config_example_matches_shape():
    example = next(b["config"] for b in _blocks("json response") if "config" in b)
    assert _keyset(example) == _keyset(_config())


def test_every_config_key_is_documented():
    missing = sorted(k for k in _all_keys(_config()) if "`" + k + "`" not in CONTRACT)
    assert missing == []


def test_reason_codes_documented():
    codes = [getattr(engine, n) for n in dir(engine) if n.startswith("R_")]
    assert len(codes) == 6
    for code in codes:
        assert "`" + code + "`" in CONTRACT


def test_endpoints_and_header_documented():
    for s in ("POST /api/device/sync", "GET /ping", "X-Device-Token", "HTTP/1.0"):
        assert s in CONTRACT


def test_db_mapping_documented():
    for s in ("rules.role", "rules.position", "rooms.hold_s", "sensors.params_json", "settings.config_version"):
        assert "`" + s + "`" in CONTRACT
