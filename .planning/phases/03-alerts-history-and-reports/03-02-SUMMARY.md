---
phase: 03-alerts-history-and-reports
plan: 02
subsystem: backend-parametrization-and-validation
tags: [fastapi, sqlalchemy, postgresql, jinja2, validation, sensors, settings, spanish-errors]
status: complete

requires:
  - phase: 03-alerts-history-and-reports
    provides: alerts.check_range / resolve_alerts, records.add_event, config events text, offline_timeout_s watchdog setting
provides:
  - "control.update_sensor: validated edit of name, room, unit, enabled and valid min/max (six whitelisted columns), with alert re-check and a version bump only for device-document fields"
  - "control.get_settings / update_settings: sync_ms 500..60000 and offline_timeout_s 5..600 with the two-interval rule; badge threshold max(5 s, 2 x sync_ms)"
  - "GET/POST /sensores (live value cells fed by dashboard.js) and GET/POST /ajustes, nav links Sensores and Ajustes"
  - "Spanish RequestValidationError and 404/405 handlers outside /api, error.html, novalidate on every form, login and register that say why when empty"
affects: [03-03 history, charts, reports and demo seeder]

actuals:
  tokens: 18800   # chars/4 over the realized diff excluding docs/evidence and uv.lock (75105 chars)
  tasks: 3
  commits: 5      # MEASURED from the plan ledger: git rev-list --count a3bf4c9..HEAD at SUMMARY write (3 feat, 2 test), plus the docs commit that follows
plan_head_before: a3bf4c943c10163fe7c17f9c03a7c0b5febcff2a

tech-stack:
  added: []
  patterns:
    - "Validation order is part of the contract: the first failing check in a fixed order is the only message shown"
    - "Row lock first (sensor row, settings rows), validate, compare with stored values, write, event and version bump in one transaction; an unchanged save rolls back and returns (False, None)"
    - "Form handlers take Form fields with default '' so empty submissions reach Spanish messages instead of FastAPI's English 422"
    - "Error handlers never echo request data: fixed Spanish text only"

key-files:
  created:
    - backend/app/templates/sensors.html
    - backend/app/templates/settings.html
    - backend/app/templates/error.html
    - tests/test_sensor_settings.py
    - tests/test_validation.py
    - docs/pruebas/03-02.md
    - docs/evidence/03-02-pytest.txt
  modified:
    - backend/app/control.py
    - backend/app/web.py
    - backend/app/main.py
    - backend/app/auth.py
    - backend/app/static/app.css
    - backend/app/templates/base.html
    - backend/app/templates/login.html
    - backend/app/templates/register.html
    - backend/app/templates/_room.html
    - backend/app/templates/alerts.html
    - tests/test_dashboard.py
    - tests/test_offline_assets.py

key-decisions:
  - "Validation of /ajustes is per field in page order (sync_ms: whole number then range; offline_timeout_s: whole number then range; then the two-interval cross-check), so 'x' and 'y' report only the sync_ms message and '499' with 'y' reports the sync_ms range."
  - "Alerts carry the room they were opened under (uq_alert_open keys on type, sensor, room), so moving a sensor to another room or disabling it resolves its out_of_range and sensor_stale alerts under both the old and the new room."
  - "A long digit string in /ajustes is treated as out of range instead of being passed to int() (Python's 4300-digit limit would otherwise raise an English ValueError)."
  - "Static-file 404s also render the Spanish page (only /api/ delegates to FastAPI's JSON handlers); the device endpoint keeps its own 422 JSON."

requirements-completed: [CTRL-04, CTRL-05, QUAL-03]

coverage:
  - id: D1
    description: "Sensor editor end to end: a narrower valid range opens an out_of_range alert within 2.5 s, a wider one resolves it in the same request, a rename bumps config_version and reaches the simulator within 2.5 s"
    requirement: "CTRL-04"
    verification:
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_sensor_edits_reach_alerts_and_the_simulator"
        status: pass
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_valid_save_redirects_and_the_range_drives_the_out_of_range_alert"
        status: pass
    human_judgment: false
  - id: D2
    description: "Editor boundaries, adjacency, empties, NFC and control characters, message order and precision; hardware columns never written"
    requirement: "CTRL-04"
    verification:
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_name_length_boundary"
        status: pass
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_the_editor_never_writes_hardware_columns"
        status: pass
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_decimal_comma_survives_a_save_and_is_shown_back_in_full"
        status: pass
    human_judgment: false
  - id: D3
    description: "Global parameters: ranges 500..60000 ms and 5..600 s, offline at least twice the interval, only ASCII whole numbers, version bump only for sync_ms, badge threshold follows the interval"
    requirement: "CTRL-05"
    verification:
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_the_offline_timeout_must_be_at_least_two_sync_intervals"
        status: pass
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_the_badge_threshold_follows_the_sync_interval"
        status: pass
      - kind: integration
        ref: "tests/test_sensor_settings.py#test_only_ascii_whole_numbers_are_accepted"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every POST form route answers an empty or garbage submission with a Spanish 400/404 page, every template form has novalidate, the device endpoint keeps its JSON 422"
    requirement: "QUAL-03"
    verification:
      - kind: integration
        ref: "tests/test_validation.py#test_every_post_form_route_answers_bad_input_in_spanish"
        status: pass
      - kind: integration
        ref: "tests/test_validation.py#test_every_form_tag_in_every_template_has_novalidate"
        status: pass
      - kind: integration
        ref: "tests/test_validation.py#test_the_device_endpoint_keeps_its_json_422"
        status: pass
    human_judgment: false
  - id: D5
    description: "Look of the validation error in the browser and readability of /sensores and /ajustes at 1280x720"
    requirement: "QUAL-03"
    verification:
      - kind: manual
        ref: "docs/pruebas/03-02.md#F3-02-7"
        status: pending
    human_judgment: true
    rationale: "Look and legibility on the projector are human judgments; the screenshot is taken in Plan 03-03 task 4 as the plan says"
---

# Phase 3 Plan 02: Sensor editor, global parameters and Spanish validation Summary

**The user can now tune the house from the app: each sensor's name, room, unit, active flag and valid range next to its live value (a range edit opens or clears the out-of-range alert at once and a rename reaches the simulator through the version bump), the sync interval and offline timeout with firmware-safe ranges, and every form and error page answers bad input in Spanish while the device API keeps its JSON contract.**

## Performance

- **Duration:** about 50 min of execution (single session)
- **Completed:** 2026-12-06
- **Tasks:** 3 (Task 1 tracer, Tasks 2 and 3 TDD with a RED commit each)
- **Files:** 19 changed (7 created, 12 modified), +1161 / -18 lines
- **Tests:** 247 before, 329 after (`docs/evidence/03-02-pytest.txt`, none skipped)

## Accomplishments

- Tracer: `tests/test_sensor_settings.py::test_sensor_edits_reach_alerts_and_the_simulator` runs a real uvicorn and the real `tools/simulator.py --period 400`; saving `valid_max` 100 for Distancia (reading 200 cm) leaves an active `out_of_range` alert within the 2.5 s budget, the rename bumps `config_version` by one and `devices.applied_version` follows within 2.5 s, and `valid_max` 250 resolves the alert in the same request.
- `control.update_sensor` locks the sensor row, validates in the fixed order name, room, unit, valid min, valid max, min-not-above-max, rule-room consistency, writes only the six whitelisted columns, adds one `config` event and bumps the version only when name, room or unit changed; disabling a sensor resolves its out-of-range and stale alerts, otherwise the last value is re-checked at once.
- Names and units are trimmed, NFC-normalized and counted in code points; control characters (category Cc) are refused; bounds go through `parse_number` (decimal comma, no NaN or infinity) and are shown back with every digit, so `12,25` survives a save.
- `/sensores`: one card per sensor with a `sensor-{id}-value` cell that `static/dashboard.js` keeps live, read-only driver and pin, a labelled form, a per-sensor error line that keeps what the user typed, and a "Cambios guardados" line.
- `/ajustes`: sync interval (500..60000 ms) and offline timeout (5..600 s) as ASCII whole numbers, with the rule that the timeout is at least two intervals; a changed `sync_ms` bumps the version so the device picks it up, the timeout stays server side; the dashboard badge turns "sin señal" after `max(5 s, 2 x sync_ms)`.
- QUAL-03: `novalidate` on all 10 form tags, Spanish handlers for `RequestValidationError` and 404/405 (`error.html`), `/api/device/sync` keeps its 422 JSON and other `/api/` paths keep JSON, login and register with empty fields answer 400 with a Spanish message, and `tests/test_validation.py` sweeps every POST route with ids 1 and 999 for empty and garbage submissions.
- `docs/pruebas/03-02.md` rows F3-02-1..8 (F3-02-7 stays Pendiente for Plan 03-03).

## Task Commits

1. **Task 1: tracer, sensor editor with live values** - `a704b9b` (feat)
2. **Task 2 RED: failing tests for the global parameters form** - `97b3446` (test)
3. **Task 2 GREEN: sync interval and offline timeout with validation** - `3f5a9a7` (feat)
4. **Task 3 RED: failing tests for Spanish validation on every form** - `6053b37` (test)
5. **Task 3 GREEN: novalidate, Spanish handlers, error page, evidence** - `8a1e74a` (feat)

**Plan metadata:** the docs commit with this SUMMARY follows. STATE.md and ROADMAP.md are left to the orchestrator as instructed.

## TDD Gate Compliance

Tasks 2 and 3 each have a RED commit (29 and 10 failing tests, every one failing on the planned behavior: missing `/ajustes` and `get_settings`, 422 JSON instead of the Spanish 400 page, missing `novalidate`, missing `main._validation_error`) followed by a GREEN commit. No separate refactor commits were needed. The tracer (Task 1) is not TDD by design.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] A shadowed test function**
- **Found during:** Task 3 evidence run
- **Issue:** the settings test for the failing-check order reused the name `test_the_first_failing_check_wins_in_the_fixed_order` of the sensor test, so Python silently dropped the sensor one (328 instead of 329 tests).
- **Fix:** renamed the settings one to `test_settings_first_failing_check_wins_in_the_fixed_order`.
- **Files modified:** tests/test_sensor_settings.py
- **Commit:** 8a1e74a

**2. [Rule 2 - Missing critical] Alerts opened under the old room**
- **Found during:** Task 1 design
- **Issue:** `uq_alert_open` keys on type, sensor and room, and `resolve_alerts` filters by room, so moving a sensor to another room would have left its old alert active forever.
- **Fix:** when the room changes (or the sensor is disabled) the out-of-range and stale alerts are resolved under both the old and the new room before the re-check.
- **Files modified:** backend/app/control.py
- **Commit:** a704b9b

**3. [Rule 2 - Missing critical] A 6000-digit form value**
- **Found during:** Task 2 GREEN
- **Issue:** Python limits `int()` of a long digit string with a ValueError whose message is English.
- **Fix:** strings over nine digits are treated as out of range (`_whole_number`), so the Spanish range message appears; covered by `test_only_ascii_whole_numbers_are_accepted`.
- **Files modified:** backend/app/control.py
- **Commit:** 3f5a9a7

### Interpretations (no scope change)

- `docs/pruebas/03-02.md` carries the real execution date 2026-12-06 (same choice as 03-01) instead of the planning date 2026-12-02.
- The `/ajustes` validation order is per field in page order (see key-decisions); the plan text allowed reading it as all formats first.
- The tests post a few extra rooms/rows directly through `db_session` (a second room, a deleted rule, a deleted `offline_timeout_s` row) to reach branches the single seeded room cannot.
- The sweep lists no POST route in `EMPTY_IS_A_NOOP`: every empty form today answers 400 or 404.

**Total deviations:** 3 auto-fixed (1 bug, 2 missing-critical) plus 4 interpretations. **Impact:** none on scope; all plan truths hold.

## Authentication Gates

None.

## Issues Encountered

None open. As noted by Plan 03-01, the real `casa` database keeps null `valid_min`/`valid_max` and has no `offline_timeout_s` row (15 s default): out-of-range alerts there start firing once ranges are saved from `/sensores`. Nothing in this plan touched that database.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. `/sensores`, `/ajustes` and their POSTs are behind `require_user` and covered by the AUTH-04 route sweep (T-03-10); the editor writes only six columns, proven by a test that posts pin, driver, deadband and poll_ms (T-03-08); sync and offline values are integer-only, range-checked and cross-checked (T-03-09); names are NFC-normalized, control characters refused, output autoescaped, `dashboard.js` writes only `textContent` (T-03-11); the error handlers render fixed text and never echo input (T-03-12). No package was installed (`pyproject.toml` and `uv.lock` unchanged).

## Self-Check

- Created files exist: sensors.html, settings.html, error.html, test_sensor_settings.py, test_validation.py, docs/pruebas/03-02.md, docs/evidence/03-02-pytest.txt.
- Commits a704b9b, 97b3446, 3f5a9a7, 6053b37, 8a1e74a exist in `git log`.
- Acceptance greps: `def update_sensor` 1, `normalize` 3, `sensor-{{ s.id }}-value` 1, `dashboard.js` in sensors.html 1, `/sensores` and `/ajustes` in base.html 1 each, `def update_settings|def get_settings` 2, `SYNC_MS_MAX|OFFLINE_S_MAX` 6, `RequestValidationError` in main.py 3, `Página no encontrada` in main.py 1, `novalidate` 1 in each of login, register and settings, `^| F3-02-` rows 8.
- `uv run pytest -q tests/test_sensor_settings.py -k sensor_edits_reach_alerts_and_the_simulator`: 1 passed. `uv run pytest -q tests/test_httpmini.py -k sync_bad_body_422` and `tests/test_sync.py -k snapshot_online_boundary` still pass inside the full run.
- `uv run pytest -q -rs`: 329 passed, none skipped; `docs/evidence/03-02-pytest.txt` ends with that line.
- STATE.md and ROADMAP.md not modified; the untracked paths listed in the dispatch (`.gsd/`, `.planning/quick/`, `.planning/milestone.lock`, `docs/documentacion/`, `tools/md_to_docx.py`, `tools/check_borrador.py`, `docs/.DS_Store`) and `.planning/state.json` were not staged.

## Self-Check: PASSED

## Next Phase Readiness

Ready for 03-03. Sensors now carry the valid ranges the report and history screens can group by, `config` events with what `sensor` and `settings` appear in Actividad reciente, and row F3-02-7 (validation screenshot) is queued with F3-01-9 for the final human checkpoint in Plan 03-03, task 4.
