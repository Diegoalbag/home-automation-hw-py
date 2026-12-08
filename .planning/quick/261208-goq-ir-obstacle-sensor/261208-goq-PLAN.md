---
phase: quick-261208-goq
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - shared/sala_config.json
  - firmware/drivers.py
  - firmware/pins.py
  - shared/engine_cases.py
  - tests/test_firmware_loop.py
  - tests/test_pins.py
  - tools/simulator.py
  - backend/app/demo_history.py
  - backend/app/seed.py
  - tests/test_sync.py
  - tests/test_models.py
  - tests/test_reasons.py
  - tests/test_alerts.py
  - tests/test_sensor_settings.py
  - tests/test_dashboard.py
  - tests/test_history.py
  - tests/test_records.py
  - tools/design_artifacts.py
  - tests/test_design_artifacts.py
  - docs/diseno/pines.md
  - docs/diseno/conexiones.mmd
  - docs/diseno/planta-sala.svg
  - docs/diseno/componentes.md
  - docs/diseno/flujo.mmd
  - docs/contract.md
  - docs/decisiones.md
autonomous: true
requirements: [DEV-01, MAQ-03]

estimate:
  tokens: 120000
  raw_tokens: 120000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "shared/sala_config.json sensor 3 is {name Obstáculo, unit null, driver digital, pin 14, poll_ms 100, deadband 0, params {invert: true, smooth: 1}} and the Sala trigger list is [{sensor_id 3, op ==, threshold 1, hyst 0}, {sensor_id 2, op ==, threshold 1, hyst 0}]: the rule reads oscuro Y (obstáculo O movimiento)"
    - "firmware/drivers.py Digital with invert=True returns 1.0 when the pin reads 0 and 0.0 when it reads 1; invert defaults to False so the PIR is unchanged; the warm-up window still returns 0.0 whatever the pin says"
    - "With the real config, the engine turns the Sala light on (auto:trigger) for dark + obstacle 1, and the reason text reads 'obstáculo 1 = umbral 1'"
    - "firmware/pins.py has IR_OBST = 14 (D5) and a Spanish wiring note (GND a GND, + a 3V3, OUT a D5, EN sin conectar); the two HC-SR04 constants are gone, GPIO 12 is no longer labelled, and VARIANT and CHIP_ID_SHA256 are byte-identical (test_chip_id_digest_matches passes)"
    - "The simulator and the demo history produce 0/1 obstacle readings in a window distinct from the PIR, and a fresh seed gives sensor 3 the valid range 0..1"
    - "docs/diseno is regenerated (pines.md lists Obstáculo on D5 / GPIO 14 as the IR module, conexiones.mmd puts it on the 3V3 rail without a divider), componentes.md, flujo.mmd and contract.md describe the IR module, and docs/decisiones.md has DEC-11"
    - "uv run pytest -q passes (only the known clock-dependent test_demo_history_fills_the_history_page_labelled_simulado may flake around 02:00-04:00 UTC)"
    - "The real casa database is reseeded: sensor 3 is Obstáculo/digital/pin 14, 24 h of demo rows exist, and sha256(DEVICE_TOKEN) still matches the device token_hash (checked without printing the token)"
  artifacts:
    - path: "shared/sala_config.json"
      provides: "Obstacle sensor 3 and the == 1 trigger"
      contains: "\"invert\": true"
    - path: "firmware/drivers.py"
      provides: "Digital driver with the invert parameter"
      contains: "invert"
    - path: "firmware/pins.py"
      provides: "IR_OBST pin constant and wiring note"
      contains: "IR_OBST = 14"
    - path: "docs/decisiones.md"
      provides: "DEC-11 decision entry"
      contains: "## DEC-11"
    - path: "docs/diseno/pines.md"
      provides: "Regenerated pin table"
      contains: "Obstáculo"
  key_links:
    - from: "shared/sala_config.json"
      to: "backend/app/seed.py -> casa database -> device config document"
      via: "seed reads sensors/rooms from the config; VALID_RANGE_BY_DRIVER['digital'] gives 0..1"
      pattern: "VALID_RANGE_BY_DRIVER"
    - from: "shared/sala_config.json"
      to: "shared/engine_cases.py _cfg_inputs"
      via: "active/inactive trigger values derived from the condition op (== 1 means active 1, clear 0)"
      pattern: "_cfg_inputs"
    - from: "firmware/pins.py IR_OBST"
      to: "shared/sala_config.json sensor 3 pin"
      via: "tests/test_pins.py equality assertion"
      pattern: "IR_OBST"
    - from: "tools/design_artifacts.py"
      to: "docs/diseno/{pines.md,conexiones.mmd,planta-sala.svg}"
      via: "test_the_committed_generated_files_are_current"
      pattern: "test_the_committed_generated_files_are_current"
---

<objective>
Replace the HC-SR04 ultrasonic distance sensor (the user's kit does not include one) with the user's LM393-type IR obstacle module on D5 (GPIO14), powered from 3.3 V, OUT active-low, EN unconnected with the jumper on. Sensor 3 becomes the digital "Obstáculo" sensor with an inverted reading (1.0 = obstacle), the Sala trigger becomes "obstáculo == 1", and every layer that assumed a distance in cm (firmware, engine cases, simulator, demo history, seed comment, design artifacts, contract, tests) follows. The real `casa` database is reseeded afterwards. Decision recorded as DEC-11.

Purpose: the defense maqueta must use hardware the user actually has; the rule "oscuro Y (obstáculo O movimiento)" keeps the Core Value demo (wave a hand at the entrance in the dark, the light turns on).
Output: updated config/firmware/backend/tools/tests/docs, regenerated docs/diseno, DEC-11, a green `uv run pytest -q`, a reseeded `casa` database.

Out of scope (do not touch): deploying to the board, plan 01-06 `tools/calibrate.py`, `firmware/device_config*`, historical test records in `docs/pruebas/*.md` and older DEC entries (they document what ran on their date), `.claude/CLAUDE.md`, and the untracked drafts under `docs/documentacion/` (report their remaining HC-SR04 mentions in the summary instead).
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@shared/sala_config.json
@firmware/pins.py
@firmware/drivers.py

Facts gathered while planning (no need to re-derive):
- `backend/app/reasons.py` already handles `==` generically (OP_TEXT "=" and NEG_OP "≠", lower-cased sensor name), so it needs NO change; only tests/test_reasons.py expectations change.
- `backend/app/seed.py` VALID_RANGE_BY_DRIVER already maps "digital" to (0, 1); the obstacle sensor gets 0..1 with no functional change.
- The hcsr04 driver stays supported everywhere (firmware REGISTRY, simulator branch, demo_history branch, seed range, design_artifacts TRIG/ECHO rows). Only the real config stops using it. Tests that need an hcsr04 sensor use a synthetic entry instead of the config's.
- With two "digital" sensors in the config, any test or tool keyed by driver name collides. Distinguish them by role: digital without params.invert = PIR (id 2), digital with params.invert true = obstacle (id 3).
- `docs/diseno/{er.mmd,pines.md,conexiones.mmd,planta-sala.svg}` are generated by `uv run python tools/design_artifacts.py`; `componentes.md` and `flujo.mmd` are hand-written.
- Tests use TEST_DATABASE_URL (separate from `casa`); the reseed in Task 3 uses DATABASE_URL from `.env`.

Git hygiene for every commit in this plan (commits approved by the user for 2026-12-08):
- Stage only the files the task lists, by explicit path. Never `git add -A` or `git add .`: the tree has unrelated untracked/modified files (.gsd/, .planning/milestone.lock, .planning/state.json, .planning/quick/261116-*, docs/documentacion/, docs/.DS_Store, tools/check_borrador.py, tools/md_to_docx.py) that must stay out.
- Never add a Co-Authored-By line to the commit message (user preference).
</context>

<tasks>

<task type="tracer">
  <name>Task 1 (tracer): obstacle sensor end-to-end through config, firmware driver, pin map and engine cases</name>
  <files>shared/sala_config.json, firmware/drivers.py, firmware/pins.py, shared/engine_cases.py, tests/test_firmware_loop.py, tests/test_pins.py</files>
  <precondition>`uv run pytest --version` works in the repo root (uv venv present).</precondition>
  <action>
Wire the one path config -> firmware driver -> engine for the IR obstacle module (DEC-11), keeping files MicroPython-compatible (no f-strings, no pytest import in shared/engine_cases.py).

1. shared/sala_config.json, sensor id 3 only: name "Obstáculo", unit null, driver "digital", pin 14, poll_ms 100, deadband 0, params {"invert": true, "smooth": 1}. Room Sala auto.trigger becomes exactly [{"sensor_id": 3, "op": "==", "threshold": 1, "hyst": 0}, {"sensor_id": 2, "op": "==", "threshold": 1, "hyst": 0}] (obstacle first, PIR second, so trigger positions keep their meaning). Leave "version", sensors 1 and 2, require, hold_s, min_on_s, min_off_s and the light untouched.

2. firmware/drivers.py, class Digital: add an `invert=False` keyword before `**_`, store it as an int 0/1, and in read() keep the warm-up check first (returns 0.0 while now_ms is below the warm-up window), then return float((1 if pin value else 0) XOR invert). Update the docstring: digital input for the PIR and the IR obstacle module; invert=True for active-low outputs such as the LM393 module (OUT low = obstacle), so 1.0 always means detected (DEC-11); 0.0 during warm-up (D-04). Do not change Adc, Hcsr04, REGISTRY or make() (the hcsr04 echo_pin check stays; the class stays unused but supported).

3. firmware/pins.py: delete the HCSR04_TRIG and HCSR04_ECHO constants and the HC-SR04 wiring paragraph. Add `IR_OBST = 14` with the comment "D5, modulo IR de obstaculos (DEC-11)". DLABEL becomes {5: "D1", 13: "D7", 14: "D5"}. Add a wiring note paragraph in the file's existing style (Spanish, ASCII without accents like the rest of the file): Modulo IR de obstaculos (comparador LM393, DEC-11): GND -> GND, + -> 3V3 (riel + derecho de la protoboard), OUT -> D5, EN sin conectar (puente puesto); OUT queda en bajo con un obstaculo y el firmware lo invierte (params.invert), asi 1 = obstaculo; alimentado a 3,3 V, la salida no necesita divisor; D6 (GPIO12) queda libre. Do NOT touch VARIANT, CHIP_ID_SHA256, BOARD, LDR, PIR, LIGHT_SALA, ADC_CHANNELS, GPIO_OK, AVOID or the header lines (tests recompute the digest from docs/evidence/chip-id.txt).

4. shared/engine_cases.py: `_cfg_inputs` currently computes the trigger's active value as threshold - 1 and the inactive value as 200, which is wrong for "==". Add a small helper that returns (active, inactive) for a condition by op: "<" and "<=" give (t - 1, t + hyst + 1); ">" and ">=" give (t + 1, t - hyst - 1); "==" gives (t, t - 1 if t >= 1 else t + 1). Use it for the first trigger condition and rename the keys "hand"/"nohand"/"hand_id" to "obst"/"clear"/"obst_id" everywhere they are used in the file (including _vals and the test bodies). The inline `_room()` generic cases stay as they are (the engine is sensor-agnostic); only reword their comment so sensor 3 is described as "a generic '<' trigger, independent of sala_config.json".

5. tests/test_pins.py: replace `_by_driver` with a role lookup (adc sensor; digital without params.invert = PIR; digital with params.invert true = obstacle). Assert adc pin == p.LDR, PIR pin == p.PIR, obstacle pin == p.IR_OBST and obstacle params["invert"] is True; gpios = [p.PIR, p.IR_OBST, p.LIGHT_SALA] unique, in GPIO_OK, not in AVOID, in DLABEL; and that pins.py no longer defines HCSR04_TRIG or HCSR04_ECHO (hasattr). Keep the "no null pin" loop. Leave test_variant_matches_chip_id and test_chip_id_digest_matches unchanged.

6. tests/test_firmware_loop.py: `sensor_ids(cfg)` returns (adc id, PIR id, obstacle id) by the same role rule; `levels(cfg)` returns the obstacle's active value from the trigger condition (threshold 1 for "==") and the clear value 0.0 instead of threshold - 1 and params max_cm (rename the hand/far locals accordingly; the outage/hand-leaves scenario around line 337 keeps its meaning with clear = 0.0). In the null-pin test (around line 808) replace the lookup of the config's hcsr04 sensor with an inline synthetic hcsr04 entry (id 9, pin 1, driver "hcsr04", params with echo_pin None, timeout_us 12000, max_cm 200) so the missing-echo check stays covered; keep the REGISTRY assertion {"adc", "digital", "hcsr04"}. Add a test (same fake-machine import harness as the existing driver test) covering Digital invert: with a stub pin object exposing value() assigned to the driver's pin attribute, invert=True reads 1.0 for pin 0 and 0.0 for pin 1; invert=False reads 1.0 for pin 1; invert=True with warmup_s=60 reads 0.0 at now_ms 59999 with pin 0, then 1.0 at 60000; and drivers.make() on the real obstacle entry of sala_config.json builds a Digital that honours invert.

Commit when the verify passes: `feat(261208-goq): IR obstacle sensor replaces the HC-SR04 in the config, firmware and engine cases` (only the six files above).
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest tests/test_engine.py tests/test_firmware_loop.py tests/test_pins.py -q</automated>
  </verify>
  <done>The three test modules pass, including the new Digital invert test and the unchanged chip-id digest test; config-derived engine cases turn the light on for dark + obstacle 1; one commit with the six files and no Co-Authored-By line.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: simulator, demo history, seed and backend tests follow the obstacle sensor</name>
  <files>tools/simulator.py, backend/app/demo_history.py, backend/app/seed.py, tests/test_sync.py, tests/test_models.py, tests/test_reasons.py, tests/test_alerts.py, tests/test_sensor_settings.py, tests/test_dashboard.py, tests/test_history.py, tests/test_records.py</files>
  <precondition>PostgreSQL is running and `.env` defines TEST_DATABASE_URL (the backend tests already depend on it).</precondition>
  <behavior>
    - sim_values(cfg, 0.0, 40.0): sensor 2 (PIR) = 1.0, sensor 3 (obstacle) = 0.0
    - sim_values(cfg, 12.0, 40.0) (phase 0.3): sensor 3 = 1.0, sensor 2 = 0.0
    - sim_values(cfg, 20.0, 40.0): sensor 3 = 0.0; sensor 1 still 0.5x/1.5x of 16000 at t=0/t=20
    - Fresh seed: sensor 3 valid range (0, 1); seeded drivers == {"adc", "digital"}
    - reason_text for dark + obstacle 1 == "Auto: luminosidad N < umbral T y obstáculo 1 = umbral 1"
  </behavior>
  <action>
Make the remaining runtime producers and every backend test match the new sensor 3 (DEC-11) without weakening what each test checks.

1. tools/simulator.py sim_values: digital sensors no longer all fire in the same quarter. The k-th digital sensor by id order (k = 0, 1, ...) is 1.0 during quarter (k mod 4) of each period, else 0.0, so the PIR (first digital) keeps quarter 0 and the obstacle (second digital) takes quarter 1, the window the hand used before. Keep the adc and hcsr04 branches unchanged (hcsr04 stays supported for any config). Update the docstring accordingly.

2. backend/app/demo_history.py _candidate: the first digital sensor by id keeps the current evening-presence profile; any later digital sensor gets the former hand profile (1.0 with probability 0.03, else 0.0) using exactly one rng.random() call so the random stream length is unchanged. This needs the sensor's ordinal among digital sensors: compute it once in generate() (sensors are already sorted by id) and pass it in, or derive it from config inside _candidate; keep the function pure and deterministic. Keep the hcsr04 branch and the stale_sensor choice (first digital = PIR) unchanged.

3. backend/app/seed.py: no functional change; only reword the VALID_RANGE_BY_DRIVER comment so it says digital sensors (PIR and the IR obstacle module) use 0..1 and hcsr04 (still supported) uses params.max_cm.

4. Tests, retargeted (run the eight modules, fix every failure; grep the tests for Distancia, cm, hcsr04, sensor 3 and /sensores/3 to find them all):
   - tests/test_sync.py test_sim_values_follow_the_config_thresholds: the behaviors above (obstacle 0 at t=0, 1 at t=12, 0 at t=20, and PIR 0 at t=12 so the two windows are distinct).
   - tests/test_models.py test_seed_sala: drivers == {"adc", "digital"}, and sensor 3 is digital with pin 14 and params invert true.
   - tests/test_reasons.py: rename DIST/DIST_T to OBST/OBST_T; obstacle values are 1 (active) and 0 (clear) instead of DIST_T - 2 and 200. Expected texts: trigger "Auto: luminosidad %d < umbral %d y obstáculo 1 = umbral 1"; first-trigger-wins keeps "obstáculo" in and "movimiento" out when both hold, and the second case (obst 0) stays "Auto: luminosidad 1000 < umbral %d y movimiento 1 = umbral 1"; idle lists "(obstáculo 0 ≠ umbral 1, movimiento 0 ≠ umbral 1)"; missing values print "(obstáculo — ≠ umbral 1, movimiento — ≠ umbral 1)".
   - tests/test_alerts.py: the out-of-range tests (one alert then resolve, equal bounds, null bounds, list order, message format) move from sensor 3 to sensor 1 (Luminosidad), keeping the same explicit limits and values; message assertions name "Luminosidad". Keep the unit-suffix coverage: in the message-format test set the target sensor's unit to "cm" in db_session before syncing so "100,7 cm" is still asserted, and in the first out-of-range test assert the seeded "raw" unit is not shown. The stale-sensor tests keep sensor 3 but report it with 1.0 instead of 80.0 and expect "Obstáculo" in the message. The seed test expects sensor 3 range (0, 1) with comment "digital (obstáculo)".
   - tests/test_sensor_settings.py: retarget the module's default sensor from 3 (Distancia) to 1 (Luminosidad): the form dict becomes name "Luminosidad", unit "raw", valid_min "0", valid_max "65535"; every helper default sensor_id=3 and every literal "/sensores/3", "?ok=3", sensor_id == 3 and names[3] becomes 1; expected stored name/unit/valid_max become "Luminosidad"/"raw"/65535; the rename target "Distancia frontal" becomes "Luminosidad sala". Scale the range scenario into ADC values: current value 30000, valid_max 20000 opens out_of_range, valid_max 40000 resolves it. In the live simulator test, poll until sensor 1 has a last_value (the simulator's adc values start near 8000), then valid_max "1000" must open out_of_range within the same SYNC_S + HARNESS_SLACK_S budget, the rename must bump the version and be applied, and valid_max "65535" must leave no active out_of_range; update the failure messages to match.
   - tests/test_dashboard.py: sensor 3 last_value 1.0 and expected value_text {1: "12000", 2: "1", 3: "1"}.
   - tests/test_history.py: charts page asserts by_id[1]["unit"] == "raw" and by_id[3]["unit"] == "" plus by_id[3]["name"] == "Obstáculo" instead of the cm unit; the report test keeps both halves of its point (raw is hidden, a real unit is shown) by giving one sensor a real unit in db_session before calling history.report, and also asserts the null-unit sensor 3 shows "".
   - tests/test_records.py: rename the pure-function fixture sensor name "Distancia" to "Obstáculo" and its expected text to "Sensor Obstáculo editado (ana)".

Commit when the verify passes: `feat(261208-goq): simulator, demo history and backend tests follow the obstacle sensor` (only the eleven files above).
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest tests/test_sync.py tests/test_models.py tests/test_reasons.py tests/test_alerts.py tests/test_sensor_settings.py tests/test_dashboard.py tests/test_history.py tests/test_records.py -q</automated>
  </verify>
  <done>All eight modules pass (test_history::test_demo_history_fills_the_history_page_labelled_simulado may flake only around 02:00-04:00 UTC; note it, do not chase it); no assertion was deleted without an equivalent replacement; one commit with the eleven files and no Co-Authored-By line.</done>
</task>

<task type="auto">
  <name>Task 3: design artifacts, contract and DEC-11, full suite, then reseed casa</name>
  <files>tools/design_artifacts.py, tests/test_design_artifacts.py, docs/diseno/pines.md, docs/diseno/conexiones.mmd, docs/diseno/planta-sala.svg, docs/diseno/componentes.md, docs/diseno/flujo.mmd, docs/contract.md, docs/decisiones.md</files>
  <precondition>`.env` defines DATABASE_URL and DEVICE_TOKEN for the real casa database, and PostgreSQL is running.</precondition>
  <reversibility rating="costly">seed --reset drops every table of casa (users included); the DB holds only seed and demo data, the user approved reseeding, and both commands rebuild it from sala_config.json.</reversibility>
  <action>
1. tools/design_artifacts.py (per DEC-11): add a per-sensor kind helper that returns "ir" for a digital sensor whose params.invert is true and the driver name otherwise. Add "ir" to PROPOSED ({"pin": 14}) and to COMPONENT ("Módulo IR de obstáculos (LM393)"); pin_rows uses the kind for the proposal and component lookup and stores it on each row (new "kind" key); keep the hcsr04 TRIG/ECHO split and its divider edge for configs that still use it. connections_mermaid wires adc and ir rows to the r3v3 rail and the rest to rvin (the IR module runs at 3.3 V, no divider). Update the PROPOSED comment (obstacle module on GPIO14 per DEC-11; hcsr04 proposal kept for configs that use it). Then regenerate with `uv run python tools/design_artifacts.py`; er.mmd must come out unchanged (no model change).

2. tests/test_design_artifacts.py: `_with_pins` sets the PIR pin from "pir" and the obstacle pin from a new "obst" key (role rule as in Task 1), and keeps trig/echo handling for hcsr04 sensors. Expected rows become ["Luminosidad", "Movimiento", "Obstáculo", "Luz Sala"] (and with "Luz Cocina" in the ordering test); the null-pin proposal for Obstáculo is ("GPIO 14", "D5"); the one-null case uses obst=None; the conflict test's second case becomes two signals on one GPIO between PIR and obstacle; the pin table has header plus four rows; the floor plan names "Obstáculo". Retarget the connection-diagram test: with the real config the IR node is on the 3V3 rail and there is no divider note; add a synthetic config (real config plus an appended hcsr04 sensor id 4 "Distancia", pin 12, echo_pin 15) that still yields the TRIG/ECHO rows and the "divisor 1 kΩ / 2 kΩ" note, so that path stays covered. The component-list test's required parts become ESP8266MOD, LDR, HC-SR501, LM393, 1 kΩ, 100 kΩ, PostgreSQL 18, hotspot (the 2 kΩ divider resistor is no longer part of the build).

3. docs/diseno/componentes.md (hand-written): replace the ultrasonic sensor row with "Módulo sensor de obstáculos infrarrojo (comparador LM393)" | 1 | detects a hand or object at the Sala entrance, the other trigger of the rule | GND a GND, + a 3V3 (riel + derecho de la protoboard), OUT a D5 (GPIO 14), EN sin conectar (puente puesto) | OUT queda en bajo con obstáculo y el firmware lo invierte (invert), así 1 = obstáculo; sin divisor porque se alimenta a 3,3 V; distancia de detección ajustada con el potenciómetro del módulo: [[PENDIENTE: valor usado en la maqueta]]. Write the row in Spanish like the rest of the table.

4. docs/diseno/flujo.mmd (hand-written): the sensors node lists "LDR, PIR HC-SR501, módulo IR de obstáculos".

5. docs/contract.md: in the params table add an `invert` row for driver `digital` (true invierte el nivel leído, para salidas activas en bajo como el módulo IR de obstáculos; así 1 = detectado); keep the hcsr04 rows (driver still supported); make the `warmup_s` description say PIR. In the config example, sensor 3 becomes the obstacle entry (name, unit null, driver digital, poll_ms 100, deadband 0, params {"invert": true, "smooth": 1}; keep the example's pin style) and the trigger example becomes {"sensor_id": 3, "op": "==", "threshold": 1, "hyst": 0}. Fix any other prose there that describes sensor 3 as a distance.

6. docs/decisiones.md: append "## DEC-11 Módulo IR de obstáculos en lugar del HC-SR04" after DEC-10, same field layout as DEC-08/DEC-10 (Fecha 2026-12-08, Contexto, Decisión, Consecuencias, Evidencia, Reversibilidad), in Spanish. Contexto: the user's kit has no HC-SR04 (planned in D-05 and DEC-07 on D6/D5) but has an IR obstacle module (LM393, pins GND/+/OUT/EN). Decisión: sensor 3 «Obstáculo», driver digital, pin 14 (D5), params invert true and smooth 1, powered from 3V3 with no divider, EN sin conectar con el puente puesto; trigger obstáculo == 1 with hyst 0; rule «oscuro Y (obstáculo O movimiento)»; Digital gains `invert`; the Hcsr04 driver stays in firmware/drivers.py unused. Consecuencias: D6 (GPIO12) queda libre, so D2 and D6 are now the free outputs (amends the DEC-07 consequence of a single free output); the 1 kΩ / 2 kΩ divider is no longer needed; casa reseeded with seed --reset and demo_history --hours 24 (users must register again); the board must receive the new firmware and config before it syncs with the reseeded backend, because the previous Digital ignores invert and would read the obstacle inverted; earlier records (docs/pruebas 01-03, 02-02, 03-01, 03-02) keep «Distancia» because they document what ran on their date; detection distance is set with the module potentiometer in the calibration session. Evidencia: the pytest run of this task and the regenerated docs/diseno/pines.md. Reversibilidad: reversible (config and one driver parameter; the Hcsr04 driver is kept).

7. Run the full suite `uv run pytest -q` and fix anything still red (only the known clock-dependent history test may flake around 02:00-04:00 UTC; note it, do not chase it). Commit: `docs(261208-goq): design artifacts, contract and DEC-11 for the IR obstacle module` (only the nine files above).

8. Reseed the real database after the suite is green: `uv run python -m backend.app.seed --reset`, then `uv run python -m backend.app.demo_history --hours 24`. If a uvicorn server is listening on port 8000 (`lsof -nP -iTCP:8000 -sTCP:LISTEN`), do not kill it; note in the summary that the user should restart it. Then check with a short `uv run python -c` that loads `.env` with python-dotenv, opens DATABASE_URL through backend.app.db.make_engine and prints only: sensor 3 (name, driver, pin, params_json), the readings count with source 'demo', and a boolean `token_ok` = sha256(DEVICE_TOKEN) equals Device.token_hash for casa-sala. Never print DEVICE_TOKEN, DATABASE_URL or the hash. Nothing from this step is committed.
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest -q</automated>
  </verify>
  <done>Full suite green (known clock flake excepted and noted); docs/diseno regenerated with er.mmd unchanged; DEC-11 present; one commit with the nine files and no Co-Authored-By line; casa reseeded with sensor 3 = Obstáculo/digital/14, demo readings count > 0 and token_ok True, with no secret printed.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| `.env` secrets -> reseed/verification commands | DEVICE_TOKEN and DATABASE_URL are read by local commands whose output lands in the transcript and the summary |
| backend config document -> ESP8266 firmware | the board applies whatever sensor params the backend sends; an older firmware ignores unknown params |
| generated docs -> delivered documentation | docs/diseno and docs/contract.md are graded artifacts copied out of the repo |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-goq-01 | Information disclosure | Task 3 reseed verification | high | mitigate | The check prints only a `token_ok` boolean, sensor 3 fields and a row count; DEVICE_TOKEN, DATABASE_URL and token_hash are never echoed; seed stores only sha256(DEVICE_TOKEN) as before |
| T-goq-02 | Tampering | Old firmware receiving the new config | medium | mitigate | DEC-11 consequence and the summary state the board must get the new firmware (Digital with invert) before syncing with the reseeded backend; no deploy happens in this plan |
| T-goq-03 | Information disclosure | Regenerated docs/diseno files | low | mitigate | Existing test_generated_docs_hold_no_secrets runs in the full suite |
| T-goq-04 | Denial of service | `seed --reset` on casa | low | accept | Drops only seed/demo data the user approved discarding; both commands rebuild it deterministically from sala_config.json |
| T-goq-05 | Repudiation | Commits pulling in unrelated files | low | mitigate | Each task stages its files by explicit path; no `git add -A` |
</threat_model>

<verification>
- `uv run pytest -q` passes (only tests/test_history.py::test_demo_history_fills_the_history_page_labelled_simulado may flake around 02:00-04:00 UTC).
- `git show --stat HEAD~2..HEAD` lists only files from this plan; no commit message contains Co-Authored-By.
- `git diff HEAD~3 -- docs/diseno/er.mmd` is empty and `uv run pytest tests/test_pins.py::test_chip_id_digest_matches -q` passes (pins digest untouched).
- Reseed check prints sensor 3 Obstáculo/digital/14, demo count > 0 and token_ok True.
</verification>

<success_criteria>
- Sensor 3 is the IR obstacle module everywhere the live system reads it (config, firmware driver with invert, engine cases, simulator, demo history, seed range, design docs, contract), and the Sala rule is "oscuro Y (obstáculo O movimiento)".
- The hcsr04 driver remains supported and still covered by tests through synthetic configs.
- DEC-11 recorded; three commits on master; the casa database reseeded with a valid device token.
</success_criteria>

<output>
Create `.planning/quick/261208-goq-ir-obstacle-sensor/261208-goq-SUMMARY.md` when done. Include: the three commit hashes, the full-suite result line, the reseed check output (no secrets), whether a server on :8000 needs a restart, that users must register again, the firmware-before-sync warning for the board, and the remaining HC-SR04 mentions left on purpose (docs/pruebas history, older DEC entries, .claude/CLAUDE.md, untracked docs/documentacion drafts).
</output>
