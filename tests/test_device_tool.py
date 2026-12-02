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

MODULES = {
    "engine": "shared/engine.py",
    "engine_cases": "shared/engine_cases.py",
    "app": "firmware/app.py",
    "net": "firmware/net.py",
    "drivers": "firmware/drivers.py",
    "pins": "firmware/pins.py",
    "httpmini": "firmware/httpmini.py",
    "cfgstore": "firmware/cfgstore.py",
}
PLAIN = ["shared/sala_config.json", "firmware/main.py"]


def run_tool(args, cfg_path=None, env_extra=None):
    env = dict(os.environ)
    env.pop("MPREMOTE_PORT", None)
    env.pop("CASA_SHIP", None)
    env.pop("MPY_CROSS", None)
    if cfg_path is not None:
        env["DEVICE_CONFIG"] = str(cfg_path)
    if env_extra:
        env.update(env_extra)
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
    for name in ("deploy", "set-host", "ip", "watch", "engine-cases", "compile", "token"):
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


def _segments(argv):
    """Split a mpremote argv at its `+` separators."""
    segs, cur = [], []
    for a in argv:
        if a == "+":
            segs.append(cur)
            cur = []
        else:
            cur.append(a)
    segs.append(cur)
    return segs


def _one_call(res):
    assert res.returncode == 0, res.stdout + res.stderr
    lines = mpremote_lines(res)
    assert len(lines) == 1
    return argv_of(lines[0])


def _exec_and_copies(argv):
    segs = _segments(argv)
    ex = next(s for s in segs if "exec" in s)
    cp = next(s for s in segs if "cp" in s and "exec" not in s and s[-1] == ":")
    assert segs.index(ex) < segs.index(cp), "stale files must be removed before copying"
    code = ex[ex.index("exec") + 1]
    copied = cp[cp.index("cp") + 1 : -1]
    return code, copied


def test_deploy_ships_mpy_and_removes_stale_py(cfg):
    res = run_tool(["--dry-run", "deploy"], cfg, {"CASA_SHIP": "mpy"})
    argv = _one_call(res)
    code, copied = _exec_and_copies(argv)
    assert "os.remove" in code
    for name in MODULES:
        assert name + ".py" in code
    assert copied == ["firmware/bin/mpy/%s.mpy" % n for n in MODULES] + PLAIN
    assert [c for c in copied if c.endswith(".py")] == ["firmware/main.py"]
    assert ":device_config.json" in argv and str(cfg) in argv
    assert argv[-1] == "reset"
    compiles = [l for l in res.stdout.splitlines() if l.startswith("mpy-cross:")]
    assert len(compiles) == len(MODULES)
    for name in MODULES:
        assert any(("-s %s.py" % name) in l for l in compiles), name


def test_deploy_ships_py_and_removes_stale_mpy(cfg, tmp_path):
    res = run_tool(["--dry-run", "deploy"], cfg, {"CASA_SHIP": "py"})
    argv = _one_call(res)
    code, copied = _exec_and_copies(argv)
    assert "os.remove" in code
    for name in MODULES:
        assert name + ".mpy" in code
    assert copied == list(MODULES.values()) + PLAIN
    assert ".mpy" not in " ".join(copied)
    assert not [l for l in res.stdout.splitlines() if l.startswith("mpy-cross:")]
    assert ":device_config.json" in argv and str(cfg) in argv
    assert argv[-1] == "reset"

    res = run_tool(["--dry-run", "deploy"], tmp_path / "no-such-config.json", {"CASA_SHIP": "py"})
    argv = _one_call(res)
    assert ":device_config.json" not in argv
    assert "reset" in argv


def test_compile_without_mpy_cross_exits_4(tmp_path):
    out = tmp_path / "mpy"
    res = run_tool(["compile", "--out-dir", str(out)], env_extra={"MPY_CROSS": str(tmp_path / "no-such-mpy-cross")})
    assert res.returncode == 4
    assert "falta mpy-cross" in res.stdout + res.stderr
    assert not list(out.glob("*.mpy")) if out.exists() else True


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
    assert set(env) == {"DEVICE_TOKEN", "DATABASE_URL", "TEST_DATABASE_URL", "SECRET_KEY"}
    assert env["DEVICE_TOKEN"] == "CHANGE-ME"
    assert env["SECRET_KEY"] == "CHANGE-ME"
    for k in ("DATABASE_URL", "TEST_DATABASE_URL"):
        assert urlsplit(env[k]).password == "CHANGE-ME"
    for path in ("firmware/device_config.json", ".env"):
        ign = subprocess.run(["git", "check-ignore", "-q", path], cwd=str(ROOT))
        assert ign.returncode == 0, "%s must be git-ignored" % path
        tracked = subprocess.run(["git", "ls-files", path], cwd=str(ROOT), capture_output=True, text=True)
        assert tracked.stdout.strip() == "", "%s must not be tracked" % path


ENV_LINES = [
    "DATABASE_URL=postgresql+psycopg://casa:not-a-real-pw-1@localhost:5432/casa\n",
    "TEST_DATABASE_URL=postgresql+psycopg://casa:not-a-real-pw-2@localhost:5432/casa_test\n",
    "# comentario que debe sobrevivir\n",
    "DEVICE_TOKEN=CHANGE-ME\n",
]


@pytest.fixture
def env_file(tmp_path):
    p = tmp_path / "entorno.txt"
    p.write_text("".join(ENV_LINES))
    return p


def _env_value(path, key):
    for line in path.read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None


def test_token_writes_both_files_without_printing(cfg, env_file):
    extra = {"CASA_ENV_FILE": str(env_file)}
    res = run_tool(["--dry-run", "token"], cfg, extra)
    assert res.returncode == 0
    assert "dry-run" in res.stdout
    assert json.loads(cfg.read_text())["device_token"] == "CHANGE-ME"
    assert env_file.read_text() == "".join(ENV_LINES)

    res = run_tool(["token"], cfg, extra)
    assert res.returncode == 0, res.stdout + res.stderr
    token = json.loads(cfg.read_text())["device_token"]
    assert len(token) == 32 and token != "CHANGE-ME"
    assert _env_value(env_file, "DEVICE_TOKEN") == token
    assert env_file.read_text().splitlines(keepends=True)[:3] == ENV_LINES[:3]
    assert len(env_file.read_text().splitlines()) == 4
    assert token not in res.stdout + res.stderr
    for key in ("DATABASE_URL", "TEST_DATABASE_URL", "DEVICE_TOKEN"):
        assert key in res.stdout
    assert "not-a-real-pw" not in res.stdout + res.stderr

    again = run_tool(["token"], cfg, extra)
    assert again.returncode == 0
    assert json.loads(cfg.read_text())["device_token"] == token
    assert _env_value(env_file, "DEVICE_TOKEN") == token
    assert token not in again.stdout + again.stderr


def test_token_check_and_missing_env_file(cfg, env_file, tmp_path):
    extra = {"CASA_ENV_FILE": str(env_file)}
    assert run_tool(["token"], cfg, extra).returncode == 0
    token = json.loads(cfg.read_text())["device_token"]

    ok = run_tool(["token", "--check"], cfg, extra)
    assert ok.returncode == 0
    assert "token ok" in ok.stdout
    assert token not in ok.stdout + ok.stderr

    env_file.write_text(env_file.read_text().replace(token, "otro-valor"))
    bad = run_tool(["token", "--check"], cfg, extra)
    assert bad.returncode == 1
    assert token not in bad.stdout + bad.stderr and "otro-valor" not in bad.stdout + bad.stderr

    missing = tmp_path / "no-existe.env"
    fresh = tmp_path / "fresh_config.json"
    shutil.copy(EXAMPLE, fresh)
    res = run_tool(["token"], fresh, {"CASA_ENV_FILE": str(missing)})
    assert res.returncode == 2
    assert not missing.exists()
    assert json.loads(fresh.read_text())["device_token"] == "CHANGE-ME"
