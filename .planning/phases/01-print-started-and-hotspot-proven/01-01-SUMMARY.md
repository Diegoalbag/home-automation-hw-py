---
phase: 01-print-started-and-hotspot-proven
plan: 01
subsystem: infra
tags: [uv, python-3.14, fastapi, uvicorn, postgresql, psycopg, asyncio, rule-engine, pytest]
status: complete

requires: []
provides:
  - "uv project pinned to Python 3.14 with the seven approved exact pins (plus python-dotenv at the lock's version)"
  - "FastAPI backend with GET /ping and POST /api/device/sync (X-Device-Token, fail closed, pydantic validation)"
  - "firmware/httpmini.py: asyncio-streams HTTP/1.0 client with hard timeout, proven against uvicorn[standard] over real sockets"
  - "shared/engine.py: import-free rule engine (require/trigger/hold, hysteresis, dwell, manual/default)"
  - "shared/sala_config.json: default config, test fixture and contract example, pin keys null until chip-id (D-07)"
  - "Local PostgreSQL 18.7 reachable from the venv's psycopg 3.3.9 (casa_test), evidence recorded"
affects: [01-02, 01-03, 01-04, 01-05, phase-02]

actuals:
  tokens: 8000
  tasks: 3
  commits: 4
plan_head_before: a6d25d029e2a7f7c18b836f54ad17447bd95a654

tech-stack:
  added: [fastapi 0.162.2, uvicorn[standard] 0.54.0, sqlalchemy 2.1.8, psycopg[binary] 3.3.9, python-dotenv 1.2.4, pytest 9.2.0, esptool 5.6.0, mpremote 1.29.0]
  patterns:
    - "Secrets are loaded in Python with python-dotenv from the git-ignored env file at the repo root (backend and tests/conftest.py); never via a CLI flag"
    - "Shared firmware/CPython code is import-free or uses try/except import, no f-strings, so it runs on MicroPython and CPython"
    - "Test cases shared with the device live in plain-assert modules (shared/engine_cases.py), collected by pytest through a star import"

key-files:
  created:
    - pyproject.toml
    - uv.lock
    - .python-version
    - .gitignore
    - backend/app/main.py
    - firmware/httpmini.py
    - tests/conftest.py
    - tests/test_httpmini.py
    - tests/test_engine.py
    - shared/engine.py
    - shared/engine_cases.py
    - shared/sala_config.json
    - tools/check_postgres.py
    - docs/pruebas/01-01.md
    - docs/evidence/01-01-pytest.txt
  modified: []

key-decisions:
  - "Env loading via python-dotenv inside the app and tests instead of `uv run --env-file`, because a secret-read hook blocks any Bash command containing the env file name (user decision)"
  - "python-dotenv declared explicitly in pyproject at 1.2.4, the version already in the lock via uvicorn[standard]"
  - "PostgreSQL 18 (Homebrew) is the database, superseding the SQLite text in .claude/CLAUDE.md and STACK.md"
  - "No GPIO number written anywhere (D-07); pin-bearing config keys are null until esptool chip-id in Plan 01-04"

patterns-established:
  - "Reason codes, not texts, leave the engine (manual, default, auto:trigger, auto:hold, auto:idle, auto:dwell)"
  - "Sync endpoint answers with the device's own config_version and omits config when versions match"

requirements-completed: []
requirements-progress:
  MAQ-04: "Backend half done (0.0.0.0, /ping, sync, httpmini over real sockets, LAN IP test). Hotspot cold-boot proof is Plan 01-04"
  DEV-01: "Decision logic done and tested on CPython. On-device run is Plan 01-04, breadboard behavior Plan 01-05"
  DATA-03: "Foundation only: psycopg reaches PostgreSQL 18 casa_test. Models and schema are Plan 01-03"
  MAQ-01: "Pending: maqueta photos deferred by the user to the end of the phase"
  MAQ-02: "Pending: maqueta photos deferred by the user to the end of the phase"

duration: "not measured across the Task 1 user gate; continuation (Tasks 2-3) about 25 minutes"
completed: 2026-11-14
---

# Phase 01 Plan 01: Laptop-side walking skeleton Summary

**Pinned Python 3.14 project with a FastAPI /ping and device-sync backend, a MicroPython-safe HTTP/1.0 client proven over real sockets on uvicorn[standard], and an import-free rule engine with the Sala config document, all green in 28 pytest cases plus a live PostgreSQL 18 connection check.**

## Accomplishments

- Task 1 gate resolved by the user: the seven PyPI pins approved, PostgreSQL 18.7 installed and listening on localhost only (role `casa`, databases `casa` and `casa_test`), the git-ignored env file in place. The three user-run checks (ignore status, URL validation, `casa|casa_test` login) are recorded as passed by the user and were not re-run.
- Task 2 (tracer): project scaffolded and pinned to Python 3.14.7; backend on 0.0.0.0 answers `/ping` 200 and `/api/device/sync` 200/401/422; `httpmini` verified against `uvicorn[standard]` 0.54.0 (httptools + uvloop active), which settles the RESEARCH caveat that HTTP/1.0 had only been checked on h11. Black-hole timeout stays within 1.5 s with the event loop never stalling over 50 ms; refused port and oversized response fail fast. The LAN-IP test ran and passed (10/10).
- Task 3 (TDD): RED commit then GREEN. 18 engine cases pass, including D-09 default rule, hysteresis band, dwell, hold boundaries to the millisecond, stale readings, empty groups, upper median, and the portability guard that scans `shared/engine.py` for banned constructs.
- Evidence: `docs/evidence/01-01-pytest.txt` (28 passed, `postgres ok 180007 casa_test`) and `docs/pruebas/01-01.md` with rows F1-01-1 to F1-01-8.

## Task Commits

| Task | Name | Commit |
|------|------|--------|
| 1 (closeout) | Blocking user gate: `.gitignore` | a1364e1 |
| 2 | Tracer: pinned project, backend, httpmini, postgres check | e495c86 |
| 3 RED | Failing engine cases and portability guard | 1ffa5c8 |
| 3 GREEN | Engine, Sala config, test table, evidence | 17250b5 |

## Deviations from Plan

### User decision

**1. [Env loading] `uv run --env-file .env` replaced by python-dotenv in Python**
- **Reason:** a PreToolUse secret-read hook blocks any Bash command containing the env file name, so the plan's `--env-file` commands cannot run.
- **Change:** `backend/app/main.py` and `tests/conftest.py` call `load_dotenv(<repo root>/.env)`. The plan's inline psycopg check became `tools/check_postgres.py` (run with `uv run python tools/check_postgres.py`), which prints only `postgres ok <version> <db>`. `python-dotenv==1.2.4` was added explicitly to pyproject; the lock already held that version through `uvicorn[standard]`, so no new package resolved.
- **Files:** pyproject.toml, uv.lock, backend/app/main.py, tests/conftest.py, tools/check_postgres.py
- **Commit:** e495c86

### Auto-fixed Issues

None beyond the above. Notes on small plan interpretations:
- `tools/check_postgres.py` is an addition to the plan's `files_modified` (needed by the decision above and makes the DB evidence reproducible).
- `_token_valid` compares UTF-8 bytes with `secrets.compare_digest` so a non-ASCII header cannot raise TypeError.
- The `test_cases_module_has_no_pytest_import` guard checks for `import pytest` / `from pytest` lines rather than the substring, since a header comment may legitimately say the word.

## Pending items for later plans

- **Maqueta photos (MAQ-01, MAQ-02):** deferred by the user to the end of the phase. `docs/evidence/maqueta/` does not exist yet; Plan 01-03 Task 3 must not treat the absence as a pass.
- `.claude/CLAUDE.md` and `.planning/research/STACK.md` still describe SQLite; PostgreSQL is the decided database. Plan 01-03 updates STACK.md and PROJECT.md; `.claude/CLAUDE.md` is left for the user.
- Unmeasured on hardware: engine on MicroPython 1.29 and single-precision floats (A1, A8) are settled by the on-device run in Plan 01-04.
- `DEVICE_TOKEN` is not yet in the env file; Plan 01-04 adds it. The server logs a warning and answers 401 until then (fail closed).

## Threat Flags

None. The only new surface is the planned `/ping` and `/api/device/sync` on 0.0.0.0, already in the plan's threat model. The sync log line carries no token; the check script prints no URL or password.

## Known Stubs

None. `POST /api/device/sync` deliberately holds no config document in this phase and echoes the device's own version, as the plan and contract define.

## Self-Check: PASSED

- Files verified present: pyproject.toml, uv.lock, .python-version, .gitignore, backend/app/main.py, firmware/httpmini.py, tests/conftest.py, tests/test_httpmini.py, tests/test_engine.py, shared/engine.py, shared/engine_cases.py, shared/sala_config.json, tools/check_postgres.py, docs/pruebas/01-01.md, docs/evidence/01-01-pytest.txt.
- Commits verified: a1364e1, e495c86, 1ffa5c8, 17250b5.
- `uv run pytest -q`: 28 passed. `uv run python --version`: 3.14.7. Config check: `config ok, no GPIO before chip-id`.
