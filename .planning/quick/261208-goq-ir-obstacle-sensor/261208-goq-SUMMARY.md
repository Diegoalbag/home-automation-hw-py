---
phase: quick-261208-goq
plan: 01
subsystem: sensors
tags: [ir-obstacle, lm393, digital-driver, invert, esp8266, dec-11]
status: complete
requires: []
provides:
  - "Sensor 3 is the digital Obstáculo (IR module, GPIO14 / D5, params.invert)"
  - "Digital driver invert parameter"
  - "DEC-11"
affects: [firmware, backend-demo-history, simulator, docs-diseno, contract]
key-files:
  created: []
  modified:
    - shared/sala_config.json
    - firmware/drivers.py
    - firmware/pins.py
    - shared/engine_cases.py
    - tools/simulator.py
    - backend/app/demo_history.py
    - backend/app/seed.py
    - tools/design_artifacts.py
    - docs/diseno/pines.md
    - docs/diseno/conexiones.mmd
    - docs/diseno/planta-sala.svg
    - docs/diseno/componentes.md
    - docs/diseno/flujo.mmd
    - docs/contract.md
    - docs/decisiones.md
decisions:
  - "DEC-11: IR obstacle module (LM393) replaces the HC-SR04; trigger obstáculo == 1; hcsr04 driver kept but unused"
metrics:
  completed: 2026-12-08
  tasks: 3
  commits: 3
  plan_head_before: a137a9cd7b8972fbded8476a972fe97080acf80b
actuals:
  tasks: 3
  commits: 3
---

# Quick 261208-goq: IR obstacle sensor Summary

Sensor 3 is now the LM393 IR obstacle module on D5 (GPIO14), powered from 3V3, read through `Digital(invert=True)` so 1.0 means obstacle; the Sala rule is "oscuro Y (obstáculo O movimiento)".

## Commits

| Task | Hash | Message |
|------|------|---------|
| 1 (tracer) | 102960e | feat(261208-goq): IR obstacle sensor replaces the HC-SR04 in the config, firmware and engine cases |
| 2 | e4e4c09 | feat(261208-goq): simulator, demo history and backend tests follow the obstacle sensor |
| 3 | 910b278 | docs(261208-goq): design artifacts, contract and DEC-11 for the IR obstacle module |

## Results

- Full suite: `406 passed in 145.02s` (after the last fix; no flake seen).
- `docs/diseno/er.mmd` unchanged; `firmware/pins.py` VARIANT and CHIP_ID_SHA256 untouched (`test_chip_id_digest_matches` passes).
- Reseed of `casa`: `seed --reset` reported "1 dispositivo, 1 habitación(es), 3 sensores, 3 reglas, config_version=1"; `demo_history --hours 24` reported "8615 lecturas, 224 eventos, 3 alertas (origen demo)". No server was listening on :8000, so nothing needs restarting.

## What changed

- Config: sensor 3 `Obstáculo`, digital, pin 14, poll 100 ms, `params {invert: true, smooth: 1}`; Sala trigger `[sensor 3 == 1, sensor 2 == 1]`.
- Firmware: `Digital` gets `invert` (default False, PIR unchanged, warm-up still returns 0.0); `pins.py` has `IR_OBST = 14`, the HC-SR04 constants and the GPIO12 label are gone, Spanish wiring note added.
- `shared/engine_cases.py` derives active/clear values from the trigger op (`==` gives t / t-1).
- Simulator: the k-th digital sensor fires in quarter k (PIR quarter 0, obstacle quarter 1). Demo history: later digital sensors get a rare 0/1 profile with one `rng.random()` per step.
- `design_artifacts.py`: new `ir` kind (D5, 3V3 rail, no divider); hcsr04 TRIG/ECHO rows and divider note kept for configs that use it. `docs/diseno` regenerated; `componentes.md`, `flujo.mmd`, `contract.md` (new `invert` row, obstacle example) updated; DEC-11 added.
- Tests retargeted. Range/settings/alert tests that used the cm distance sensor now use Luminosidad (unit "raw", range 0..65535); a synthetic hcsr04 entry keeps the TRIG/ECHO and missing-echo paths covered; new `test_digital_driver_invert`.

## Deviations from Plan

None in scope. Minor choices:
- `shared/engine_cases.py` test renamed `test_dark_and_hand_turns_on_then_hold_then_off` to `test_dark_and_obstacle_turns_on_then_hold_then_off` for consistency.
- `tests/test_history.py::test_a_sparser_step_still_follows_the_storage_rule` now reads each sensor's deadband from the config instead of the hardcoded 500/0/1 (sensor 3 deadband is now 0).
- In `tests/test_records.py` the sim reading for sensor 3 changed from 80.0 to 1.0 (in range for the 0..1 digital sensor).
- The plan-level commit ledger (protocol 0c) was not created; `commits: 3` was measured afterwards with `git rev-list --count a137a9c..HEAD`.

## Issues Encountered

**Reseed verification step was blocked.** The final check (print sensor 3 fields, demo readings count and `token_ok`, which loads `.env` through python-dotenv and reads `DEVICE_TOKEN`) was denied twice by the auto-mode permission classifier, once with the token comparison and once without it. I did not work around it. The reseed and demo seeding themselves ran and printed the counts above. Not verified: sensor 3 row in `casa` (Obstáculo / digital / 14), the demo reading count by source, and `token_ok`. The seed uses the existing token the same way as before, so `token_ok` is expected True, but it is unconfirmed. The user can run the check themselves or grant the permission.

## User actions and warnings

- **Users must register again** (`seed --reset` dropped every table in `casa`).
- **Firmware before sync:** the board must receive the new firmware (Digital with `invert`) and config before it syncs with the reseeded backend; the old `Digital` ignores `invert` and would read the obstacle inverted. No deploy was done here.
- Restart uvicorn if the user starts it later; none was running now.
- Wiring: IR module GND to GND, + to 3V3 rail, OUT to D5, EN unconnected (jumper on). D6 (GPIO12) is free.
- The detection distance is set with the module potentiometer; `componentes.md` carries a `[[PENDIENTE: valor usado en la maqueta]]` for it.

## Remaining HC-SR04 / Distancia mentions left on purpose

- `docs/pruebas/01-03.md`, `02-02.md`, `03-01.md`, `03-02.md` and older DEC entries (they document what ran on their date).
- `.claude/CLAUDE.md`.
- Untracked drafts `docs/documentacion/avance-docente.md` and `docs/documentacion/borrador-inicial.md` (not touched).
- Code paths for the still-supported hcsr04 driver (`firmware/drivers.py`, simulator, demo_history, seed range, `design_artifacts.py`) and the tests that cover them with synthetic configs.

## Known Stubs

None.

## Self-Check: PASSED

Commits 102960e, e4e4c09 and 910b278 exist on master; every file listed under key-files is tracked and modified in those commits; `uv run pytest -q` gave 406 passed. The reseed verification is the one unconfirmed item (see Issues Encountered).
