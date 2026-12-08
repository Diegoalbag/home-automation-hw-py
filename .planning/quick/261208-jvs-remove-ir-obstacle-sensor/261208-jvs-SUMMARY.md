---
phase: quick-261208-jvs
plan: 01
subsystem: sala-config, firmware, calibration, backend-tests, design-docs
tags: [remove-sensor, ldr, pir, dec-12, deploy]
requires: [261208-goq]
provides:
  - two-sensor Sala (Luminosidad + Movimiento), rule "oscuro Y movimiento"
  - DEC-12 (DEC-11 superseded)
affects: [shared/sala_config.json, firmware/pins.py, tools/calibrate.py, docs/diseno, docs/contract.md]
key-files:
  modified:
    - shared/sala_config.json
    - firmware/pins.py
    - firmware/drivers.py
    - shared/engine_cases.py
    - tools/calibrate.py
    - tools/simulator.py
    - tools/design_artifacts.py
    - backend/app/demo_history.py
    - backend/app/seed.py
    - docs/decisiones.md
    - docs/contract.md
    - docs/diseno/pines.md
status: complete
commits: 3
plan_head_before: 194b3cb047d86c34fc90167ac594d41ad5529856
actuals:
  tasks: 3
  commits: 3
estimate_note: no token actuals recorded (estimate scale not measured in this run)
completed: 2026-12-08
---

# Quick 261208-jvs: remove the IR obstacle sensor Summary

The IR obstacle module (sensor 3, D5 / GPIO14) is gone from every live layer. The Sala keeps Luminosidad (LDR, A0, sensor 1) and Movimiento (PIR, D7 / GPIO13, sensor 2). The rule is now "oscuro Y movimiento", with the calibrated LDR band (14677 / 3490) intact. The new firmware is on the board and boots clean.

## Commits

| Task | Hash | Message |
|------|------|---------|
| 1 (tracer) | d300485 | feat(261208-jvs): drop sensor 3 from the config, pin map, engine cases and calibration tool |
| 2 | 30363c4 | feat(261208-jvs): simulator, demo history and backend tests follow the two-sensor Sala |
| 3 | f974938 | docs(261208-jvs): design artifacts, contract and DEC-12 for the two-sensor Sala |

No commit has a Co-Authored-By line. Commit d300485 also records the calibrated LDR band that tools/calibrate.py had written into the working tree.

## Verification

- Full suite: `415 passed in 152.33s (0:02:32)` (the known clock-dependent history test did not fail in this run).
- Removal gate `git grep -n -i -e 'obst' -e 'LM393' -e 'infrarroj' -e 'hand_straddles' -- firmware shared tools backend tests docs/contract.md docs/diseno` printed nothing (exit 1).
- docs/diseno/er.mmd unchanged; test_chip_id_digest_matches passes (VARIANT and CHIP_ID_SHA256 untouched).
- tools/calibrate.py is covered without a board by the new `test_main_writes_the_ldr_band_and_deploys` and its dry-run twin.

## Deploy findings

- `tools/device.py deploy` runs one mpremote chain: an exec that removes only the eight `<module>.mpy` names if present, then `fs cp` of MODULES + PLAIN (shared/sala_config.json, firmware/main.py), then the device_config copy only if that local file exists, then reset. It never writes or removes calibration.txt.
- Override used: `DEVICE_CONFIG=/nonexistent/device_config.json`, so the device_config copy was skipped without reading the local file. The dry-run line contained sala_config.json, pins.py and engine_cases.py and no device_config or calibration.
- Board root before and after: device_config.json 254 bytes both times (untouched). calibration.txt does not exist on the board (it lives only on the laptop), so nothing to lose. Changed files: drivers.py 2774 -> 2756, engine_cases.py 10522 -> 10127, pins.py 2563 -> 2240, sala_config.json 1572 -> 1192.
- PRE line (board before deploy): `PRE 1 14677 3490`, identical to the laptop's band.
- CHK line (after): `CHK [1, 2] [2] 14677 3490 0`.
- `tools/device.py engine-cases`: `engine cases OK`.
- `tools/device.py watch 20`: no Traceback; control loop ticking with `vals={2: ..., 1: ...}` (sensors 1 and 2 only). The board was still trying to join the Wi-Fi network (`net try` / `net fail`, net_ok=0) during the watch, so the hotspot was probably off or out of range. This is unrelated to the removal but means no server sync was checked.

## Deviations from Plan

**1. [Rule 1 - consistency] Removed `test_pir_alone_triggers` from shared/engine_cases.py.** It depended on the dropped `pir_on` / `clear` keys and, with a single trigger, it duplicated `test_dark_and_motion_turns_on_then_hold_then_off`. Commit d300485.

Otherwise the plan ran as written.

## Known leftovers (on purpose)

- The casa database was NOT reseeded: the app still lists "Obstáculo" and may open a sensor-without-data alert for it until `seed --reset` (DEC-12 says so; threat T-jvs-05 accepted).
- docs/evidence/calibration.txt (untracked) still holds the three removed lines of the 2026-12-08 run.
- docs/pruebas history and older DEC entries are untouched (DEC-11 only got the superseded line).
- `.planning/phases/01-print-started-and-hotspot-proven/01-06-PLAN.md` still names the removed hand-check helper and the HC-SR04 steps; it needs a revision before plan 01-06 is verified.
- Digital `invert` and the Hcsr04 driver stay in firmware/drivers.py, unused.

## Self-Check: PASSED

- Commits d300485, 30363c4, f974938 exist and are the only 3 commits since plan_head_before.
- docs/decisiones.md contains `## DEC-12`; docs/diseno/pines.md lists Luminosidad, Movimiento and Luz Sala only.
