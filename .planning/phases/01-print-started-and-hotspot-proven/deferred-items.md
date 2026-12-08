# Deferred items (Phase 01)

## From plan 01-05 (found 2026-12-07)

- `tests/test_history.py::test_demo_history_fills_the_history_page_labelled_simulado` fails when the suite runs at about 02:56 UTC.
  The demo history is generated relative to the wall clock (`demo_history.py` line 246, `end = datetime.now(...)`) and the
  assertion `"Dispositivo casa-sala desconectado" in events.text` expects the offline event on page 1 of `/historial?tipo=eventos`.
  At this hour the simulated night produces more light events, so the offline event lands on page 2. Not caused by plan 01-05
  (no pin or config value is read by the demo history). Out of scope here; belongs to plan 03-03 / Phase 3 (make the test
  independent of the clock, for example by freezing `end`). The other 403 tests passed on the same run.

Update 2026-12-08 (later run of plan 01-05): the same test passed in the full suite (404 passed, 0 failed, 0 skipped) at a
different hour of the day, which confirms the clock dependence. The underlying fragility remains for Phase 3 to fix.
