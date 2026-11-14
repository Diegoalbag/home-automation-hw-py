"""tools/device.py without a board: every run is --dry-run or fails validation first."""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = str(ROOT / "tools" / "device.py")
EXAMPLE = ROOT / "firmware" / "device_config.example.json"

NINE = [
    "shared/engine.py",
    "shared/engine_cases.py",
    "shared/sala_config.json",
    "firmware/main.py",
    "firmware/app.py",
    "firmware/net.py",
    "firmware/drivers.py",
    "firmware/pins.py",
    "firmware/httpmini.py",
]


def run_tool(args, cfg_path=None):
    env = dict(os.environ)
    env.pop("MPREMOTE_PORT", None)
    if cfg_path is not None:
        env["DEVICE_CONFIG"] = str(cfg_path)
    return subprocess.run(
        [sys.executable, TOOL] + args, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=30
    )


def mpremote_lines(res):
    return [l for l in res.stdout.splitlines() if l.startswith("mpremote:")]


def argv_of(line):
    return shlex.split(line[len("mpremote:"):])


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "device_config.json"
    shutil.copy(EXAMPLE, p)
    return p


def test_help_lists_subcommands():
    res = run_tool(["--help"])
    assert res.returncode == 0
    for name in ("deploy", "set-host", "ip", "watch", "engine-cases"):
        assert name in res.stdout


def test_set_host_rejects_invalid_ip(cfg):
    before = cfg.read_text()
    res = run_tool(["--dry-run", "set-host", "999.1.1.1"], cfg)
    assert res.returncode == 2
    assert "IP inválida" in res.stdout + res.stderr
    assert mpremote_lines(res) == []
    assert cfg.read_text() == before


def test_set_host_local_only_rewrites_backend_host(cfg):
    before = json.loads(cfg.read_text())
    res = run_tool(["set-host", "10.1.2.3", "--local-only"], cfg)
    assert res.returncode == 0
    assert mpremote_lines(res) == []
    after = json.loads(cfg.read_text())
    assert after["backend_host"] == "10.1.2.3"
    for k in before:
        if k != "backend_host":
            assert after[k] == before[k]
    assert set(after) == set(before)


def test_set_host_is_one_mpremote_call(cfg):
    res = run_tool(["--dry-run", "set-host", "172.20.10.2"], cfg)
    assert res.returncode == 0
    lines = mpremote_lines(res)
    assert len(lines) == 1
    argv = argv_of(lines[0])
    assert "exec" in argv and "reset" in argv
    code = argv[argv.index("exec") + 1]
    assert "'172.20.10.2'" in code
    assert argv.index("exec") < argv.index("reset")


def test_deploy_is_one_call_with_all_files(cfg, tmp_path):
    res = run_tool(["--dry-run", "deploy"], cfg)
    assert res.returncode == 0
    lines = mpremote_lines(res)
    assert len(lines) == 1
    argv = argv_of(lines[0])
    for f in NINE:
        assert f in argv
    assert ":" in argv and "reset" in argv
    assert ":device_config.json" in argv
    assert str(cfg) in argv

    res = run_tool(["--dry-run", "deploy"], tmp_path / "no-such-config.json")
    lines = mpremote_lines(res)
    assert len(lines) == 1
    argv = argv_of(lines[0])
    for f in NINE:
        assert f in argv
    assert ":device_config.json" not in argv
    assert "reset" in argv


def test_engine_cases_and_watch_dry_run(cfg):
    res = run_tool(["--dry-run", "engine-cases"], cfg)
    assert res.returncode == 0
    assert "engine cases OK" in res.stdout
    res = run_tool(["--dry-run", "watch", "5"], cfg)
    assert res.returncode == 0
    assert "import app" in res.stdout


def _parse_env_example():
    out = {}
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line.strip():
            k, v = line.split("=", 1)
            out[k] = v
    return out


def test_examples_hold_no_secrets():
    dev = json.loads(EXAMPLE.read_text())
    assert dev["device_token"] == "CHANGE-ME"
    assert len(dev["networks"]) == 2
    for n in dev["networks"]:
        assert n["password"] == "CHANGE-ME"
    env = _parse_env_example()
    assert set(env) == {"DEVICE_TOKEN", "DATABASE_URL", "TEST_DATABASE_URL"}
    assert env["DEVICE_TOKEN"] == "CHANGE-ME"
    for k in ("DATABASE_URL", "TEST_DATABASE_URL"):
        assert urlsplit(env[k]).password == "CHANGE-ME"
    for path in ("firmware/device_config.json", ".env"):
        ign = subprocess.run(["git", "check-ignore", "-q", path], cwd=str(ROOT))
        assert ign.returncode == 0, "%s must be git-ignored" % path
        tracked = subprocess.run(["git", "ls-files", path], cwd=str(ROOT), capture_output=True, text=True)
        assert tracked.stdout.strip() == "", "%s must not be tracked" % path
