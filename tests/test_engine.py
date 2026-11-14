import re
from pathlib import Path

from shared.engine_cases import *  # noqa: F401,F403 - pytest collects the test_* functions

ROOT = Path(__file__).resolve().parents[1]


def test_engine_source_is_portable():
    text = (ROOT / "shared" / "engine.py").read_text()
    for line in text.splitlines():
        s = line.lstrip()
        assert not s.startswith("import"), line
        assert not s.startswith("from"), line
    for banned in ("dataclass", "typing", "deque", ":=", "->"):
        assert banned not in text, banned
    assert not re.search(r"(?<![A-Za-z0-9_])[fF][rR]?[\"']", text), "f-string"


def test_cases_module_has_no_pytest_import():
    text = (ROOT / "shared" / "engine_cases.py").read_text()
    for line in text.splitlines():
        s = line.strip()
        assert not s.startswith("import pytest"), line
        assert not s.startswith("from pytest"), line
