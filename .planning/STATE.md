---
gsd_state_version: "1.0"
milestone: v1.29.0
current_phase: 2
current_phase_name: "Core Loop: The App Controls the House"
status: executing
stopped_at: Completed 02-01-PLAN.md
last_updated: "2026-12-02T20:28:05.407Z"
last_activity: 2026-12-02
last_activity_desc: Phase 2 execution started
state_head: b1c8fbcc3e4a3b8755fc230fbb1ad01f51b9706c
progress:
  total_phases: 4
  completed_phases: 0
  total_plans: 9
  completed_plans: 5
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-11-09)

**Core value:** In the live defense, a sensor change on the maqueta visibly changes the lights and appears in the app, and a setting changed in the app changes how the house behaves.
**Current focus:** Phase 2 — Core Loop: The App Controls the House

## Current Position

Phase: 2 (Core Loop: The App Controls the House) — EXECUTING
Plan: 2 of 3
Status: Ready to execute
Last activity: 2026-12-02 — Phase 2 execution started

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:**

- Total plans completed: 0
- Average duration: -
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 01 P01 | ~25min (continuation) | 3 tasks | 15 files |
| Phase 01 P02 | 5min | 2 tasks | 11 files |
| Phase 01 P03 | 30min | 3 tasks | 15 files |
| Phase 01 P04 | 10min | 4 tasks | 14 files |
| Phase 02 P01 | ~60 min | 3 tasks | 21 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Roadmap]: Coarse 4-phase vertical MVP; Core Value path (Phases 1-2) first; cut order in ROADMAP.md
- [Roadmap]: Manual on/off is desired state in the config (version bump), no command queue
- [Roadmap]: ESP32 finds the laptop via configured host + one-command mpremote update; UDP discovery deferred (EXT-04)
- [Roadmap]: Report is printable HTML saved as PDF from the browser; no server PDF (EXT-07)
- [Roadmap]: Evidence rule: each phase closes with its test-table rows and evidence files
- [Phase 01]: [Phase 01-01] Env secrets loaded with python-dotenv in app/tests (no --env-file); PostgreSQL 18 is the DB, superseding SQLite text
- [Phase 01]: [Phase 01-02]: main.py catches only Exception (KeyboardInterrupt and CancelledError pass), narrowing the catch-everything rule; recorded as DEC-06 by Plan 01-03
- [Phase 01]: DEC-05: PostgreSQL 18 local + SQLAlchemy 2.1.8 + psycopg 3.3.9, no Alembic (user decision 2026-11-14)
- [Phase 01]: DEC-06: firmware main.py catches only Exception so the board can always be interrupted
- [Phase 01]: Board is an ESP8266 dev board with USB (ESP8266MOD), not an ESP32. User chose to adapt (2026-11-15): plans 01-04/01-05 and ESP32-specific firmware/docs must be replanned for ESP8266 (single ADC A0, ~35 KB heap, flash at offset 0, ESP8266_GENERIC MicroPython).
- [Phase 01]: DEC-07: ESP8266 board, compiler route c (no compiler, .py sources shipped), device id casa-sala, no watchdog; Plan 01-05 memory gate decides
- [Phase 02]: 02-01: package approval relayed by the orchestrator (user replied 'approved' 2026-12-02); orchestrator ran the six-pin uv add, executor verified pins and lock
- [Phase 02]: 02-01: device_sync uses response_model_exclude_unset so nested pin:null survives in the config document

### Pending Todos

None yet.

### Blockers/Concerns

- [Schedule]: Exact delivery/defense date unknown (user said "under one week" on 2026-11-09); ~4 working days assumed. Confirm with user.
- [Phase 1]: Sensor list unknown: blocks sensor pockets, `pins.py`, real seed file and calibration. Generic `digital`/`adc` drivers until it arrives.
- [Phase 1]: ESP32 variant unknown: run `esptool chip-id` first (flash offset and ADC1 pins depend on it).
- [Phase 1]: Printer model, bed size and availability unknown: confirm before slicing; print fallback decision by end of Day 2.
- [Phase 1]: Hotspot path untested on the real phone (2.4 GHz, client isolation, macOS firewall): gate before feature work.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 261116-l52 | Borrador inicial de la documentación formal (16 secciones, .md + .docx) | 2026-11-16 | (sin commit) | [261116-l52-borrador-inicial-de-la-documentacion-for](./quick/261116-l52-borrador-inicial-de-la-documentacion-for/) |

## Deferred Items

Items acknowledged and deferred at milestone close, most recent first:

| Category | Item | Status | Deferred At | Milestone |
|----------|------|--------|-------------|-----------|
| *(none)* | | | | |

## Session Continuity

Last session: 2026-12-02T20:28:05.386Z
Stopped at: Completed 02-01-PLAN.md
Resume file: None
