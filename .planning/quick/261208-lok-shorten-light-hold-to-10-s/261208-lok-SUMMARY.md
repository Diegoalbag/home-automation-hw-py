---
quick_id: 261208-lok
slug: shorten-light-hold-to-10-s
status: complete
commits: 1
plan_head_before: 456f975
code_commit: 3da55a9
completed: 2026-12-08
---

# Quick 261208-lok: Sala light hold 25 s -> 10 s Summary

Sala `auto.hold_s` default lowered from 25 to 10 s (DEC-13), applied to the live `casa` DB and picked up by the board without a reset.

## Task 1 - default hold 10 s (commit 3da55a9)
- `shared/sala_config.json` `auto.hold_s` 25 -> 10 (LDR threshold 14677 / hyst 3490 untouched).
- `backend/app/seed.py` fallback and `backend/app/models.py` `server_default` 25 -> 10; `docs/contract.md` example and `docs/schema.sql` default 25 -> 10.
- DEC-13 added to `docs/decisiones.md`.
- No simulator, demo_history, UI or reasons text hardcoded 25 (reasons text reads the value); tests read `SALA["auto"]["hold_s"]` so no test edits were needed. `shared/engine_cases.py` untouched.
- `uv run pytest -q`: `415 passed in 142.16s (0:02:22)`.

## Task 2 - live system (data only, no commit)
- In one transaction: `rooms.hold_s` Sala 25.0 -> 10.0 and `bump_config_version`.
- config_version 7 -> 8. Device `casa-sala` applied_version 7 -> 8 (observed at the first check, within ~8 s, device online, last_seen advancing).
- DB `rooms.hold_s` is 10.0, which is what the sync config is built from, so the board's synced config carries hold_s 10.
- uvicorn, serial port, `.env`, `device_config.json`, `firmware/bin/` and `seed --reset` were not touched/used.

## Deviations
None.
