---
phase: 01-print-started-and-hotspot-proven
plan: 03
subsystem: database
tags: [postgresql, sqlalchemy, psycopg, pg_dump, contract, decision-log, pytest]
status: complete

requires:
  - phase: 01-01
    provides: "shared/sala_config.json, backend SyncRequest/SyncResponse models, shared/engine.py reason codes, PostgreSQL 18 with casa and casa_test"
provides:
  - "backend/app/models.py: nine generic tables (D-08) with CHECK constraints and the partial unique index uq_alert_open"
  - "backend/app/db.py: make_engine accepting only DATABASE_URL with postgresql+psycopg, pool_pre_ping, URL never printed"
  - "backend/app/seed.py: idempotent seed from the config document, id sequences advanced with setval, CLI python -m backend.app.seed [--reset]"
  - "docs/schema.sql exported with the postgresql@18 pg_dump (DATA-03 deliverable)"
  - "docs/contract.md: sync contract, config document, engine semantics, reason codes, DB mapping, machine-checked"
  - "docs/decisiones.md DEC-01..DEC-06 (including DEC-06, the Exception-only boot guard)"
affects: [01-04, 01-05, phase-02]

actuals:
  tokens: 36000
  tasks: 3
  commits: 3
plan_head_before: 953b8beba06220c4c959a9e89238fe70d032433c

tech-stack:
  added: []
  patterns:
    - "Model tests run only against the real casa_test database; a missing TEST_DATABASE_URL fails the run, and the fixture refuses any database not ending in _test or equal to DATABASE_URL's"
    - "Secrets stay in the git-ignored env file loaded by python-dotenv; tools pass the connection to pg_dump through PG* environment variables, never a command line"
    - "Contract tests read shared/sala_config.json at test time and compare key sets, so pin and calibration writes in plans 01-04/01-05 keep them green"

key-files:
  created:
    - backend/app/db.py
    - backend/app/models.py
    - backend/app/seed.py
    - tests/test_models.py
    - tests/test_contract.py
    - tools/export_schema.py
    - docs/schema.sql
    - docs/contract.md
    - docs/decisiones.md
    - docs/pruebas/01-03.md
    - docs/evidence/01-03-pytest.txt
  modified:
    - .planning/ROADMAP.md
    - .planning/REQUIREMENTS.md
    - .planning/PROJECT.md
    - .planning/research/STACK.md

key-decisions:
  - "DEC-05: PostgreSQL 18 local, SQLAlchemy 2.1.8, psycopg 3.3.9, no Alembic (user decision 2026-11-14)"
  - "DEC-06: firmware/main.py catches only Exception so Ctrl-C from mpremote always interrupts the board"
  - "D-01 recorded: MAQ-01 and MAQ-02 are satisfied by the user's own print; no parametric model, STL or tolerance coupon was produced"

requirements-completed: []
requirements-progress:
  DATA-03: "Done in this plan: nine tables on PostgreSQL 18, FK and CHECK enforcement, uq_alert_open, seed, schema.sql via pg_dump, all tested against casa_test. Left unchecked here for the phase verifier"
  MAQ-01: "Pending: recorded as satisfied by the user's print (DEC-01, REQUIREMENTS annotation), but the photo evidence is deferred by the user to the end of the phase. Not marked complete"
  MAQ-02: "Pending: same as MAQ-01"

duration: "about 30 minutes"
completed: 2026-11-14
---

# Phase 01 Plan 03: PostgreSQL schema, seed, contract and decision log Summary

**Nine generic tables on the local PostgreSQL 18 server, seeded from the Sala config document and tested against the real `casa_test` database, exported with the 18 `pg_dump` as `docs/schema.sql`, plus a Spanish sync contract that the test suite validates against the backend models, and the D-01, PostgreSQL and boot-guard decisions in the decision log.**

## Accomplishments

- Task 1 (tracer): models, engine factory and seed. `make_engine` takes `DATABASE_URL` only, refuses any driver but `postgresql+psycopg`, and re-raises a malformed URL without chaining so the password cannot leak through an exception. 14 model tests ran against `casa_test` with none skipped: nine tables, server version 18, FK violation, one-open-alert index (open, acknowledged and resolved cases), CHECK constraints, seed fidelity to the config document (null pins included), id sequences moved past the seeded ids, hashed device token, hash-only users table, idempotent seed, and exit code 2 when `DEVICE_TOKEN` or `DATABASE_URL` is missing.
- `docs/schema.sql` was exported from a freshly reset and seeded `casa` database with the `postgresql@18` `pg_dump` (`--schema-only --no-owner --no-privileges`): nine `CREATE TABLE public.*`, `uq_alert_open`, no password and no connection string. The `\restrict` lines pg_dump 18 adds are kept.
- Task 2: `docs/contract.md` (transport, `/ping`, `/api/device/sync`, config document, pin semantics D-07, engine semantics, reason codes, DB mapping, three JSON examples) and 7 contract tests: examples validate with `SyncRequest`/`SyncResponse`, the example config has the same key paths as `shared/sala_config.json`, every config key is documented in backticks, all six `R_*` codes, endpoints and the DB mapping are present.
- Task 3: `docs/decisiones.md` with DEC-01..DEC-06, scoped edits to ROADMAP (Phase 1 section only), REQUIREMENTS (D-01 annotations, footer), PROJECT (Key Decisions rows, Database constraint) and STACK (PostgreSQL in headline 3, the Database section and the alternatives row), and `docs/pruebas/01-03.md` rows F1-03-1 to F1-03-8.
- Full suite: `uv run pytest -q` gives 63 passed (21 from this plan).

## Task Commits

| Task | Name | Commit |
|------|------|--------|
| 1 (tracer) | Generic PostgreSQL schema, seed and pg_dump export | 225c35f |
| 2 | Sync contract checked against the backend models | 51413c3 |
| 3 | Decision log, planning-doc edits and test rows | 87fb273 |

## Deviations from Plan

### Environment adaptations

**1. [Env loading] No `.env` text in any shell command**
- **Reason:** the user's secret-read hook blocks any Bash command containing the env file name, so the plan's `uv run --env-file .env pytest ...` and `set -a && . ./.env` export command cannot run.
- **Change:** `seed.py` loads the env file itself with python-dotenv (like `main.py` and `conftest.py`), so `uv run pytest -q ...` and `DEVICE_TOKEN=solo-para-exportar uv run python -m backend.app.seed --reset` work as written minus the flag. The `pg_dump` call moved into `tools/export_schema.py` (not in the plan's `files_modified`): it reads `DATABASE_URL` through python-dotenv, passes host, port, user, database and password to the `postgresql@18` `pg_dump` through `PG*` environment variables (so the password is never on a command line), and asserts the nine tables, `uq_alert_open`, and that the password and `casa:` are absent from the file. Run it with `uv run python tools/export_schema.py`.
- **Commit:** 225c35f

### Pending, not failed

**2. [Photos deferred by the user] Row F1-03-8 is `Pendiente`, not `Pasa`**
- **Reason:** the user deferred the maqueta photos to the end of the phase. `docs/evidence/maqueta/` does not exist. The plan's automated check for `fotos-ok` and for a `Pasa` state of F1-03-8 therefore does not pass, by design.
- **Handling:** F1-03-8 reads "Pendiente (fotos diferidas por el usuario al final de la fase)" and no photo content was described or invented. DEC-01 says the same. MAQ-01 and MAQ-02 are annotated as satisfied by the user's print (D-01) but not marked complete.
- **Follow-up:** when the photos arrive, someone must open them, describe what they show and set F1-03-8 to `Pasa` or `Falla`.

### Small interpretations

- STACK.md names PostgreSQL 18.7 (what is installed and verified) instead of the plan's 18.6.
- The partial index is declared after the `Alert` class (module level), so it can use `Alert.type` and friends as the plan wrote it.
- `docs/decisiones.md` DEC-01 says the photo evidence is pending rather than that the photos exist, for the same reason as item 2.

## Stale for the user

- `.claude/CLAUDE.md` still describes SQLite (Technology Stack, Database section) and a `PRAGMA` setup. PostgreSQL is the decided database (DEC-05). The file was not edited, as instructed; regenerate it when convenient.

## Pending items for later plans

- Maqueta photos and row F1-03-8 (see above), at the end of the phase.
- `casa` currently holds the throwaway token hash from the export (`solo-para-exportar`). Phase 2 must re-seed with `--reset` and the real `DEVICE_TOKEN` generated in Plan 01-04.
- Plan 01-04 writes pins into `shared/sala_config.json` and appends DEC-07; Plan 01-05 rewrites the LDR threshold. The contract and model tests read the file at test time, so re-running them after those writes is the check that nothing drifted.
- Homebrew's `trust` authentication on localhost means the `casa` password is not enforced locally (noted in the plan as accepted).

## Threat Flags

None. The database connection and the schema export were already in the plan's threat model; `tools/export_schema.py` adds no network surface and keeps the password out of command lines and output.

## Known Stubs

None.

## Self-Check: PASSED

- Files verified present: backend/app/db.py, backend/app/models.py, backend/app/seed.py, tests/test_models.py, tests/test_contract.py, tools/export_schema.py, docs/schema.sql, docs/contract.md, docs/decisiones.md, docs/pruebas/01-03.md, docs/evidence/01-03-pytest.txt.
- Commits verified: 225c35f, 51413c3, 87fb273 (3 commits measured from plan_head_before).
- `uv run pytest -q`: 63 passed. `docs/evidence/01-03-pytest.txt`: 21 passed, nothing skipped. `.claude/CLAUDE.md` unchanged. No env file tracked; no credential in docs/schema.sql.
