---
phase: 03-alerts-history-and-reports
plan: 01
subsystem: backend-records-and-alerts
tags: [fastapi, sqlalchemy, postgresql, htmx, asyncio-watchdog, alerts, events, downsampling]
status: complete

requires:
  - phase: 02-core-loop-the-app-controls-the-house
    provides: database-backed sync (control.record_sync), service layer, login, house page, simulator
provides:
  - "source column (board|sim|demo|app) on readings, events and alerts, upgraded in place by models.upgrade_schema and seed --upgrade"
  - "records.py: downsampled reading storage (deadband or 10 s heartbeat), events in Spanish, recent_events"
  - "alerts.py: offline watchdog, out_of_range and sensor_stale checks, one active alert per type and source, acknowledge, status filter"
  - "GET /alertas?estado=, POST /alertas/{id}/reconocer, GET /api/actividad and the dashboard card Actividad reciente"
affects: [03-02 sensor and settings editing, 03-03 history, charts, reports and demo seeder]

actuals:
  tokens: 28000   # chars/4 over the realized diff excluding docs/evidence and uv.lock (112458 chars)
  tasks: 3
  commits: 5      # MEASURED from the plan ledger: git rev-list --count 82d5891..HEAD at SUMMARY write (3 feat, 2 test) plus the docs commit that follows
plan_head_before: 82d5891d89a297cea39d943061039b0922cf9146

tech-stack:
  added: []
  patterns:
    - "Row lock on the device (SELECT ... FOR UPDATE with populate_existing) taken by both record_sync and the watchdog before they decide"
    - "INSERT ... ON CONFLICT DO NOTHING against the partial unique index uq_alert_open for dedupe"
    - "Events are written in the same transaction as the change they record (refused changes leave none)"
    - "Real-process tests: module-scoped uvicorn with ALERT_WATCHDOG=1 and the real simulator subprocess"

key-files:
  created:
    - backend/app/records.py
    - backend/app/alerts.py
    - backend/app/templates/alerts.html
    - backend/app/templates/_timeline.html
    - tests/test_alerts.py
    - tests/test_records.py
    - docs/pruebas/03-01.md
    - docs/evidence/03-01-pytest.txt
  modified:
    - backend/app/models.py
    - backend/app/control.py
    - backend/app/main.py
    - backend/app/auth.py
    - backend/app/web.py
    - backend/app/seed.py
    - backend/app/templates/base.html
    - backend/app/templates/dashboard.html
    - backend/app/static/app.css
    - tests/conftest.py
    - tests/test_dashboard.py
    - tests/test_sync.py
    - tests/test_offline_assets.py
    - docs/decisiones.md
    - docs/contract.md
    - docs/schema.sql

key-decisions:
  - "DEC-10 (docs/decisiones.md): a four-value source column instead of a sim boolean, in-place upgrade, 10 s heartbeat, one offline_timeout_s (15 s) for both offline and stale, inclusive bounds, dedupe through uq_alert_open, watchdog every 1 s in the server process."
  - "resolve_alerts sets resolved_at = greatest(now, alert.ts), so a resolved alert never reads as resolved before it opened even if the checker and the syncer use different clocks (needed by the race test's resolved_at >= ts truth)."
  - "Device rows are locked with populate_existing, so a session that loaded the device before taking the lock still sees the latest last_seen_at."
  - "models.upgrade_schema only runs ALTER for tables that lack the column (checked with the inspector), so server starts take no table lock once the database is current."

requirements-completed: [DATA-01, DATA-02, LIVE-04, ALRT-01, ALRT-02, ALRT-03, ALRT-04]

coverage:
  - id: D1
    description: "Simulator silence opens exactly one critical 'Dispositivo desconectado' alert within 18 s and the return resolves it within 6 s with one device_online event"
    requirement: "ALRT-01"
    verification:
      - kind: integration
        ref: "tests/test_alerts.py#test_simulator_silence_opens_one_offline_alert_and_return_resolves_it"
        status: pass
      - kind: integration
        ref: "tests/test_alerts.py#test_offline_boundary_opens_at_exactly_the_timeout"
        status: pass
    human_judgment: false
  - id: D2
    description: "Readings stored downsampled (deadband strictly greater, 10 s heartbeat): 60 constant syncs store 6 rows"
    requirement: "DATA-01"
    verification:
      - kind: integration
        ref: "tests/test_records.py#test_sixty_constant_syncs_store_exactly_six_rows"
        status: pass
    human_judgment: false
  - id: D3
    description: "Events for light, mode, config, connection, login and logout, written with the change that caused them; no secrets in payloads"
    requirement: "DATA-02"
    verification:
      - kind: integration
        ref: "tests/test_records.py#test_login_register_and_logout_add_events_without_secrets"
        status: pass
      - kind: integration
        ref: "tests/test_records.py#test_user_actions_add_events_with_the_user_and_refused_ones_add_none"
        status: pass
    human_judgment: false
  - id: D4
    description: "Actividad reciente card: 20 newest events in Spanish, refreshed every 3 s, 401 without a session, concurrent writers each appear once in order"
    requirement: "LIVE-04"
    verification:
      - kind: integration
        ref: "tests/test_records.py#test_concurrent_writers_each_event_once_in_order"
        status: pass
      - kind: integration
        ref: "tests/test_dashboard.py#test_dashboard_has_the_activity_card_refreshed_every_three_seconds"
        status: pass
    human_judgment: false
  - id: D5
    description: "Out-of-range (inclusive bounds) and sensor-stale alerts open and resolve; filter, acknowledge and dedupe behave as specified; the watchdog/sync race leaves no active offline alert"
    requirement: "ALRT-02"
    verification:
      - kind: integration
        ref: "tests/test_alerts.py#test_equal_bounds_allow_only_that_exact_value"
        status: pass
      - kind: integration
        ref: "tests/test_alerts.py#test_offline_check_and_sync_race_leave_no_alert_after_the_last_sync"
        status: pass
      - kind: integration
        ref: "tests/test_alerts.py#test_one_active_alert_per_type_and_source"
        status: pass
    human_judgment: false
  - id: D6
    description: "Alert lifecycle screenshots (open, acknowledged, resolved) and readability of /alertas on the projector"
    requirement: "ALRT-04"
    verification:
      - kind: manual
        ref: "docs/pruebas/03-01.md#F3-01-9"
        status: pending
    human_judgment: true
    rationale: "Look and legibility at 1280x720 are human judgments; batched into Plan 03-03 task 4 as the plan says"
---

# Phase 3 Plan 01: Records, alerts and live activity Summary

**The house now keeps a record: readings are stored downsampled, every light, mode, configuration, connection and login change becomes a Spanish "Actividad reciente" line, and when the board or simulator goes quiet for 15 s the server opens exactly one "Dispositivo desconectado" alert that can be acknowledged and closes itself when the device returns.**

## Performance

- **Duration:** about 1 h 15 min of execution (single session)
- **Completed:** 2026-12-06
- **Tasks:** 3 (Task 1 tracer, Tasks 2 and 3 TDD with a RED commit each)
- **Files:** 24 changed (8 created, 16 modified), +1694 / -34 lines
- **Tests:** 205 before, 247 after (`docs/evidence/03-01-pytest.txt`, none skipped)

## Accomplishments

- Tracer: `tests/test_alerts.py::test_simulator_silence_opens_one_offline_alert_and_return_resolves_it` runs a real uvicorn with the watchdog and the real `tools/simulator.py` process; the alert opens within the 18 s budget, stays single over three ticks, and resolves within 6 s of the restart with one `device_online` event.
- `source` column (board, sim, demo, app) on readings, events and alerts with `ck_<table>_source` constraints; `models.upgrade_schema` adds it to an existing database in place (also at server start and with `python -m backend.app.seed --upgrade`). `docs/schema.sql` re-exported: nine tables, the three source columns, `uq_alert_open`.
- `records.py`: `should_store` / `store_reading` (deadband strictly greater or 10 s heartbeat), `event_text` and `recent_events` in Spanish with the "· simulado" tag; `GET /api/actividad` and the htmx card refreshing every 3 s.
- `control.record_sync` takes the device row lock, stores readings, light and device events, then runs `device_seen`, `check_range` and `check_stale`; `set_room_mode`, `set_manual_on` and `update_rule` accept `user_id` and write their event in the same transaction; login, register and logout write events carrying only the user id.
- `alerts.py`: offline watchdog (1 s, in the server process, logged and retried on failure), inclusive out-of-range check, stale-sensor check, `acknowledge`, `list_alerts` with the five Spanish filters; `/alertas` page with the filter form and Reconocer buttons.
- Seed sets valid ranges by driver (adc 0..65535, digital 0..1, hcsr04 0..params.max_cm) and `offline_timeout_s = 15`.
- DEC-10, the contract sentence in section 3, and `docs/pruebas/03-01.md` (rows F3-01-1..10; F3-01-9 stays Pendiente for Plan 03-03).

## Task Commits

1. **Task 1: tracer, offline alert end to end** - `43273cb` (feat)
2. **Task 2 RED: failing tests for readings, events, timeline** - `264327e` (test)
3. **Task 2 GREEN: downsampling, events, Actividad reciente** - `ef35262` (feat)
4. **Task 3 RED: failing tests for range/stale alerts, filter, acknowledge, race** - `80a4f2e` (test)
5. **Task 3 GREEN: alerts, filter, acknowledge, seed, DEC-10, schema, evidence** - `5257680` (feat)

**Plan metadata:** the docs commit with this SUMMARY follows.

## TDD Gate Compliance

Tasks 2 and 3 each have a RED commit (14 and 18 failing tests respectively, every one failing on the planned behavior: missing functions, missing routes, wrong row counts, or `resolved_at < ts`) followed by a GREEN commit. No separate refactor commits were needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] An existing test pinned "a sync adds no rows"**
- **Found during:** Task 1
- **Issue:** `test_identical_syncs_leave_identical_state_and_add_no_rows` expected `[0, 0, 0]` rows, but the first sync of a device that never reported now adds its `device_online` event, and Task 1's verify command includes `tests/test_sync.py`.
- **Fix:** changed the expected counts to `[0, 1, 0]` in Task 1; Task 2 replaced the test with `test_identical_syncs_add_rows_only_once` as planned.
- **Files modified:** tests/test_sync.py
- **Commit:** 43273cb, 264327e

**2. [Rule 1 - Bug] Resolved alert could read as resolved before it opened**
- **Found during:** Task 3 RED run of the race test
- **Issue:** the checker thread opens alerts with `now` = real now + 20 s while the sync resolves them with real now, so `resolved_at < ts`, which the plan's race truth forbids.
- **Fix:** `resolve_alerts` sets `resolved_at = greatest(now, alerts.ts)`.
- **Files modified:** backend/app/alerts.py
- **Commit:** 5257680

**3. [Rule 1 - Bug] Stale identity-map row after taking the device lock**
- **Found during:** Task 1 design
- **Issue:** `SELECT ... FOR UPDATE` on an object already in the session does not refresh its attributes, so `prev_seen` or `last_seen_at` could be stale when another connection synced in between.
- **Fix:** both lock queries use `execution_options(populate_existing=True)`.
- **Files modified:** backend/app/control.py, backend/app/alerts.py
- **Commit:** 43273cb

**4. [Rule 2 - Missing critical] upgrade_schema avoids a needless table lock**
- **Issue:** running `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` on every server start takes an ACCESS EXCLUSIVE lock even when it changes nothing, which can block behind an open reader.
- **Fix:** the inspector first finds which tables lack `source`; the ALTER (still `ADD COLUMN IF NOT EXISTS`, still one transaction) runs only for those.
- **Files modified:** backend/app/models.py
- **Commit:** 43273cb

### Interpretations (no scope change)

- The out-of-range message omits the unit when it is `raw` (same rule as the dashboard values), e.g. `Luminosidad fuera de rango: 70000 (válido de 0 a 65535)`.
- `docs/pruebas/03-01.md` carries the real execution date 2026-12-06; DEC-10 keeps the planning date 2026-12-02 as the plan specified.
- Small additions inside the planned files: Anterior/Siguiente links when the alert list has more than 50 rows; `logout` now takes a database session to write its event (an anonymous or stale-cookie logout stores nothing).

**Total deviations:** 4 auto-fixed (2 bugs, 1 blocking, 1 missing-critical) plus 3 interpretations. **Impact:** none on scope; all plan truths hold.

## Authentication Gates

None.

## Issues Encountered

None open. Per the plan, `uv run python -m backend.app.seed --upgrade` was run on the real `casa` database (additive: columns only). That database keeps `valid_min` / `valid_max` null on its sensors and has no `offline_timeout_s` row (the 15 s default applies), so out-of-range alerts only fire there once the ranges are set (Plan 03-02) or the database is re-seeded with `--reset`.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. `/alertas`, `POST /alertas/{id}/reconocer` and `/api/actividad` are the surfaces T-03-03 covers (all behind `require_user`, acknowledge is POST-only, swept by the AUTH-04 route test). The `estado` value echoed into the acknowledge redirect is checked against the five known filters and URL-quoted.

## Self-Check

- Created files exist: records.py, alerts.py, alerts.html, _timeline.html, test_alerts.py, test_records.py, docs/pruebas/03-01.md, docs/evidence/03-01-pytest.txt.
- Commits 43273cb, 264327e, ef35262, 80a4f2e, 5257680 exist in `git log`.
- Acceptance greps: `def upgrade_schema` 1, `ADD COLUMN IF NOT EXISTS source` 1, `on_conflict_do_nothing` 1, `with_for_update` in alerts.py 1 and control.py 2, `watchdog` in main.py 6, `user_id=user.id` in web.py 3, `api/actividad` and `every 3s` in dashboard.html 1 each, `DEC-10` heading 1, old Phase 2 contract sentence 0 with `DEC-10` in the contract 1, F3-01 rows 10, `Estado no válido` in alerts.py 1.
- `uv run python -m backend.app.seed --upgrade` exits 0 and prints "Esquema actualizado"; `tools/export_schema.py` prints "schema ok 9 tablas".
- `uv run pytest -q -rs`: 247 passed, none skipped. `pyproject.toml` and `uv.lock` unchanged. STATE.md and ROADMAP.md not modified by this plan; the untracked paths listed in the dispatch were not staged.

## Self-Check: PASSED

## Next Phase Readiness

Ready for 03-02. `config` events already have the `what` values `sensor` and `settings` in `records.event_text` for that plan to write; `alerts.offline_timeout_s` reads the `offline_timeout_s` setting it will make editable. Plan 03-03 reads the `source` column and closes row F3-01-9 (alert lifecycle screenshots).
