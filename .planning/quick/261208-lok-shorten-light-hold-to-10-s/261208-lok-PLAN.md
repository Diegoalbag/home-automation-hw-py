---
quick_id: 261208-lok
slug: shorten-light-hold-to-10-s
type: quick
wave: 1
autonomous: true
---

# Quick 261208-lok: shorten the Sala light hold from 25 s to 10 s

## Why
On the maqueta the PIR (HC-SR501, jumper H, time knob at minimum) emits 1-2 s pulses while there is
movement, with gaps of up to ~10 s between pulses (bench capture 2026-12-08:
`000010000010000011000000000010000100000000010000001000011...`). The user wants the light on
"as long as there is movement" and off soon after. hold_s 25 keeps it on 25 s after the last pulse;
10 s still bridges the gaps between pulses without flicker but switches off soon after movement
stops. Record as DEC-13 in docs/decisiones.md (same format as DEC-12).

## Task 1 — default hold 10 s everywhere, tests green
- `shared/sala_config.json`: `auto.hold_s` 25 -> 10. Do NOT change the calibrated LDR threshold
  14677 / hyst 3490 or the version semantics beyond what tests require.
- Change the *default* hold where it represents the Sala default: `backend/app/seed.py`
  (`auto.get("hold_s", 25)`), `backend/app/models.py` server_default, simulator/demo_history if they
  hardcode 25 for the Sala, docs/contract.md and docs/diseno text that state 25 s, any Spanish UI/
  reasons text that says 25 s. Leave `shared/engine_cases.py` cases that pass hold_s explicitly
  as they are unless a case asserts the Sala config value.
- Update tests that assert hold 25 for the Sala config (grep tests for `hold`/`25`).
- Add DEC-13 to docs/decisiones.md.
- `uv run pytest -q` must pass (the known clock-dependent
  test_history::test_demo_history_fills_the_history_page_labelled_simulado failure may be ignored
  only if it is the only failure). Commit: `feat(261208-lok): Sala light hold 25 s -> 10 s (DEC-13)`.

## Task 2 — apply to the live system without a reset
The live `casa` DB was reseeded today and has a registered user; do NOT run `seed --reset`.
- With the app's own code (backend.app.db make_engine/make_sessionmaker, backend.app.control
  bump_config_version), in ONE transaction: set `rooms.hold_s = 10` for the Sala and bump
  `config_version`. Print the new version.
- The board (online over the hotspot, syncing to the running uvicorn on port 8000 — do NOT stop or
  restart uvicorn, and do NOT use the serial port) picks the new config up on its next sync.
  Verify within ~30 s via the DB: `devices.applied_version` equals the new config_version.
- Also verify the board's synced config carries hold_s 10 if observable from the server log/DB.
- No commit for Task 2 (data only). Report the before/after version and applied_version.

## Rules
- Never read or modify `.env` or `firmware/device_config.json`; never touch `firmware/bin/`.
- Commits approved by the user for 2026-12-08; NO Co-Authored-By or other trailers.
- Create `261208-lok-SUMMARY.md` (frontmatter `status: complete`) in this directory; do not commit
  SUMMARY/STATE/PLAN (orchestrator does).
