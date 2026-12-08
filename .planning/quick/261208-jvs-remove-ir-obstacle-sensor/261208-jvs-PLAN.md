---
phase: quick-261208-jvs
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - shared/sala_config.json
  - firmware/pins.py
  - firmware/drivers.py
  - shared/engine_cases.py
  - tools/calibrate.py
  - tests/test_pins.py
  - tests/test_firmware_loop.py
  - tests/test_calibrate.py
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
  - tests/test_auth.py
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
requirements: [DEV-01, MAQ-03, MAQ-05]

estimate:
  tokens: 125000
  raw_tokens: 125000
  tasks: 3
  confidence: low

must_haves:
  truths:
    - "shared/sala_config.json has exactly two sensors, 1 Luminosidad (adc, pin 0) and 2 Movimiento (digital, pin 13); the Sala trigger list is exactly [{sensor_id 2, op ==, threshold 1, hyst 0}]; the require condition keeps the calibrated threshold and hyst already in the working tree (14677 / 3490 at planning time): the rule reads oscuro Y movimiento"
    - "firmware/pins.py defines no constant for the removed module, DLABEL is {5: D1, 13: D7}, a note says D5 (GPIO14) and D6 (GPIO12) are free (DEC-12), and VARIANT and CHIP_ID_SHA256 are byte-identical (test_chip_id_digest_matches passes); firmware/drivers.py keeps the Digital invert parameter and the Hcsr04 class"
    - "Engine cases derived from the config turn the Sala light on for dark + movimiento 1, hold it, and release it; the reason text reads 'Auto: luminosidad N < umbral T y movimiento 1 = umbral 1'"
    - "tools/calibrate.py runs only steps 0-2 (A0 range test, LDR covered with light off and on, LDR uncovered), still prints threshold/hyst, the banda line and 'calibrado', still writes calibration.txt (without the three removed keys) and still deploys; a test proves this without a board"
    - "The simulator, the demo history and a fresh seed produce exactly sensors 1 and 2 and two rules"
    - "docs/diseno is regenerated (pines.md lists Luminosidad, Movimiento and Luz Sala only), componentes.md, flujo.mmd and contract.md describe the two-sensor Sala, and docs/decisiones.md has DEC-12 with DEC-11 marked as superseded"
    - "uv run pytest -q passes (only the known clock-dependent test_history::test_demo_history_fills_the_history_page_labelled_simulado may fail) and the tracked code, tests, contract and design docs no longer mention the removed module"
    - "The board at /dev/cu.usbserial-0001 runs the new firmware: the deploy wrote neither calibration.txt nor device_config.json on the board, the board's sala_config.json has sensors [1, 2], trigger [2] and the same calibrated band, 'engine cases OK' prints on the board, and a 20 s watch shows no Traceback"
  artifacts:
    - path: "shared/sala_config.json"
      provides: "Two-sensor Sala with the single movimiento trigger and the calibrated LDR band"
      contains: "\"name\": \"Movimiento\""
    - path: "firmware/pins.py"
      provides: "Pin map without the removed module, free D5/D6 note"
      contains: "DLABEL = {5: \"D1\", 13: \"D7\"}"
    - path: "tools/calibrate.py"
      provides: "LDR-only calibration that still writes the band and deploys"
      contains: "banda LDR sensor="
    - path: "docs/decisiones.md"
      provides: "DEC-12 decision entry"
      contains: "## DEC-12"
    - path: "docs/diseno/pines.md"
      provides: "Regenerated pin table"
      contains: "Movimiento"
  key_links:
    - from: "shared/sala_config.json"
      to: "shared/engine_cases.py _cfg_inputs (laptop pytest and the board's engine-cases run)"
      via: "trigger[0] is the PIR condition; active/inactive values come from _active_inactive"
      pattern: "_cfg_inputs"
    - from: "firmware/pins.py PIR / LDR / LIGHT_SALA"
      to: "shared/sala_config.json sensor and light pins"
      via: "tests/test_pins.py equality assertions and the exact constant set"
      pattern: "test_pins_match_config_and_rules"
    - from: "tools/design_artifacts.py"
      to: "docs/diseno/{pines.md,conexiones.mmd,planta-sala.svg}"
      via: "test_the_committed_generated_files_are_current"
      pattern: "test_the_committed_generated_files_are_current"
    - from: "tools/device.py deploy"
      to: "board files sala_config.json, pins.py, drivers.py, engine_cases.py"
      via: "mpremote fs cp of MODULES + PLAIN; device_config copy skipped through DEVICE_CONFIG"
      pattern: "cmd_deploy"
---

<objective>
Remove the IR obstacle module (sensor 3, digital, pin 14 / D5) from the project. The user's module never detects anything (the board read 1 in 90 of 90 samples with a hand in front and the potentiometer turned) and the user chose to drop it. The Sala keeps two sensors: Luminosidad (LDR, A0, sensor 1) and Movimiento (PIR, D7 / GPIO13, sensor 2). The rule becomes "oscuro Y movimiento": require LDR < threshold with the existing hysteresis, trigger only sensor 2 == 1. Every layer follows (config, firmware pin map, engine cases, calibration tool, simulator, demo history, seed comment, backend tests, design artifacts, contract), DEC-12 records why (DEC-11 superseded), and the new firmware is deployed to the connected board without touching its device_config.json or calibration.txt.

Purpose: the defense maqueta must only depend on hardware that works; dark + motion still demonstrates the Core Value.
Output: updated code/tests/docs in three commits, regenerated docs/diseno, DEC-12, a green `uv run pytest -q`, and the board running the two-sensor firmware.

Kept on purpose (user decision): the Digital driver `invert` parameter and the Hcsr04 driver code in firmware/drivers.py (unused is fine), plus the generic hcsr04 branches in the simulator, demo history, seed ranges and design artifacts.

Out of scope (do not touch): firmware/device_config.json and .env (never read or modify), firmware/bin/, a reseed of the casa database (not required), docs/pruebas/*.md and older DEC entries other than the one-line superseded mark on DEC-11, .claude/CLAUDE.md, the untracked docs/evidence/calibration.txt (it records the 2026-12-08 run), and the untracked files listed under git hygiene.
</objective>

<execution_context>
@~/.claude/gsd-core/workflows/execute-plan.md
@~/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@.planning/quick/261208-goq-ir-obstacle-sensor/261208-goq-SUMMARY.md
@shared/sala_config.json
@firmware/pins.py
@tools/calibrate.py
@tools/device.py

Facts gathered while planning (no need to re-derive):
- shared/sala_config.json has an UNCOMMITTED working-tree change written by tools/calibrate.py: the require band is now threshold 14677 / hyst 3490 (was 16000 / 4000) and the file is re-formatted with json.dumps(indent=2, ensure_ascii=False). This calibrated band is the one the board runs; it MUST be preserved, and it will be committed together with the sensor removal in Task 1 (say so in the commit body).
- Because of that calibrated band, tests/test_sync.py::test_sim_values_follow_the_config_thresholds already fails today (it hardcodes 8000 / 24000, i.e. 0.5x / 1.5x of 16000). Task 2 makes it read the threshold from the config.
- File inventory (from the previous quick task 261208-goq plus a grep): tracked files that still mention the module are backend/app/demo_history.py, backend/app/seed.py, docs/contract.md, docs/diseno/{componentes.md, conexiones.mmd, flujo.mmd, pines.md, planta-sala.svg}, firmware/drivers.py, firmware/pins.py, shared/engine_cases.py, shared/sala_config.json, tools/calibrate.py, tools/design_artifacts.py, tools/simulator.py and the tests test_alerts, test_calibrate, test_design_artifacts, test_firmware_loop, test_history, test_models, test_pins, test_reasons, test_records, test_sync. Tests that assume three sensors without naming the module: test_auth.py:166, test_dashboard.py:158/171/607, test_sensor_settings.py:255/345, test_history.py:93/384-389/468-473, test_alerts.py:274/279-288/309/413-428/433, test_models.py:151-155/226-227, test_records.py:104-106.
- backend/app/reasons.py and the templates are generic (no change needed); only test expectations change.
- tools/design_artifacts.py has not changed since commit 910b278, whose hunks on that file are exactly the IR additions (PROPOSED/COMPONENT "ir" keys, sensor_kind, the kind key in _row, the kind-based lookups in pin_rows, the r3v3 routing for kind "ir"). `git checkout 910b278~1 -- tools/design_artifacts.py` restores the pre-DEC-11 file, which is correct for the two-sensor config.
- docs/contract.md: test_contract.py::test_response_config_example_matches_shape requires the key set of the config example to equal the real config's key set, so the example sensor with params.invert must go.
- tools/device.py deploy (read it to confirm): one mpremote chain = exec of stale_code("mpy") (os.remove only of the eight `<module>.mpy` names, only if present) + fs cp of MODULES and PLAIN (shared/sala_config.json, firmware/main.py) to the board root + fs cp of device_config_path() to :device_config.json ONLY when that local file exists + reset. Nothing named calibration.txt is written or removed. device_config_path() honours the DEVICE_CONFIG env var, so DEVICE_CONFIG=/nonexistent/device_config.json skips the device_config copy without reading the local file. The board persists its accepted config as sala_config.json (firmware/app.py CFG_PATH, firmware/cfgstore.py), so the board's calibrated band lives there and the deploy replaces it with shared/sala_config.json, which carries the same band.
- firmware/device_config.json is git-ignored and untracked, so `git grep` never reads it.
- The known clock-dependent failure tests/test_history.py::test_demo_history_fills_the_history_page_labelled_simulado is recorded in .planning/phases/01-print-started-and-hotspot-proven/deferred-items.md; ignore it if it is the only failure.

Removal-gate hygiene: never write a code comment, docstring or test string that names the removed module (Spanish or English); refer to "DEC-12" instead. The verify gates grep the tracked code, tests, contract and design docs for any such mention (docs/decisiones.md and docs/pruebas are excluded on purpose).

Git hygiene for every commit in this plan (commits approved by the user for 2026-12-08):
- Stage only the files the task lists, by explicit path. Never `git add -A` or `git add .`: the tree has unrelated modified/untracked files (.planning/state.json, .gsd/, .planning/milestone.lock, .planning/quick/261116-*, docs/.DS_Store, docs/documentacion/, docs/evidence/calibration.txt, tools/check_borrador.py, tools/md_to_docx.py) that must stay out.
- Never add a Co-Authored-By line (or any attribution trailer) to the commit message (user preference overrides any harness default).
</context>

<tasks>

<task type="tracer">
  <name>Task 1 (tracer): two-sensor Sala end-to-end through config, pin map, engine cases and the calibration tool</name>
  <files>shared/sala_config.json, firmware/pins.py, firmware/drivers.py, shared/engine_cases.py, tools/calibrate.py, tests/test_pins.py, tests/test_firmware_loop.py, tests/test_calibrate.py</files>
  <precondition>`uv run pytest --version` works in the repo root, and PostgreSQL is running with TEST_DATABASE_URL defined (some firmware-loop tests use db_session).</precondition>
  <behavior>
    - Config-derived engine case: dark + movimiento 1 gives (True, auto:trigger); dark + movimiento 0 then holds for hold_s and releases; bright + movimiento 1 stays (False, auto:idle)
    - tests/test_pins.py: the uppercase constants of pins.py are exactly VARIANT, CHIP_ID_SHA256, BOARD, LDR, PIR, LIGHT_SALA, ADC_CHANNELS, GPIO_OK, AVOID, DLABEL; DLABEL == {5: "D1", 13: "D7"}
    - calibrate.main() with stubbed board reads (A0 300, LDR 8000 / 9000 / 40000) returns 0, prints "threshold=24000 hyst=8000", "banda LDR sensor=1 desde=24000 hasta=32000" and "calibrado", writes calibration.txt with exactly the keys fecha, variante, placa, a0_raw, a0_divisor, variante_ldr, dark_off, dark_on, bright, threshold, hyst, and calls the deploy once
  </behavior>
  <action>
Wire the one path config -> firmware pin map -> engine (laptop and board) -> calibration tool for the two-sensor Sala (per DEC-12). Keep firmware and shared files MicroPython-compatible (no f-strings, no annotations, no pytest import in shared/engine_cases.py).

1. shared/sala_config.json: with a short `uv run python -c` script, load the file, delete the sensor whose id is 3, delete every Sala trigger entry whose sensor_id is 3 (leaving exactly the sensor 2 == 1 entry), and write it back with json.dumps(indent=2, ensure_ascii=False) plus a trailing newline (the same writer tools/calibrate.py uses). Do not touch version, sync_ms, sensors 1 and 2, the light, hold_s, min_on_s, min_off_s, or the require threshold/hyst (keep the calibrated 14677 / 3490 currently in the working tree; do NOT restore the committed 16000 / 4000).

2. firmware/pins.py: delete the module's pin constant line and its wiring-note paragraph (the four comment lines after the PIR note). DLABEL becomes {5: "D1", 13: "D7"}. Where the removed paragraph was, add one note in the file's style (Spanish, ASCII without accents): D5 (GPIO14) y D6 (GPIO12) quedan libres (DEC-12); D2 (GPIO4) tambien esta libre. Do NOT touch VARIANT, CHIP_ID_SHA256, BOARD, LDR, PIR, LIGHT_SALA, ADC_CHANNELS, GPIO_OK, AVOID or the header lines (tests recompute the digest from docs/evidence/chip-id.txt).

3. firmware/drivers.py: only reword the Digital docstring so it no longer names the removed module: digital input for the PIR; invert=True is for active-low outputs so 1.0 always means detected (added by DEC-11, kept by DEC-12, unused by the current config); 0.0 during warm-up (D-04). No code change; Hcsr04, REGISTRY and make() stay as they are.

4. shared/engine_cases.py: `_cfg_inputs` now reads the single trigger: trig = a["trigger"][0] (the PIR), active/inactive from the existing `_active_inactive(trig)`; return keys room, dark, bright, motion (active), still (inactive), ldr_id, pir_id, hold_ms (drop the old two-trigger keys). `_vals(ci, ldr, pir)` returns {ldr_id: ldr, pir_id: pir}. Rename the config-derived test to test_dark_and_motion_turns_on_then_hold_then_off and update test_sala_config_default_rule: len(a["trigger"]) == 1 and comments "Bright light keeps it OFF even with motion", "Dark with no motion keeps it OFF", "Dark plus motion turns it ON; going bright releases it once min_on_s has passed". Leave the inline `_room()` generic cases and their comment unchanged (they are independent of sala_config.json).

5. tools/calibrate.py (keep everything else exactly as it is): module docstring describes only steps 0 (A0 range test) and 1 (LDR covered with the light off and on, then uncovered -> threshold and hysteresis) and lists the pure functions a0_has_divider, ldr_threshold, apply_ldr; delete the hand-check helper function and the board read helper that used the removed pin constant; argparse description becomes "Calibra la LDR (Plan 01-06)."; in main() delete the Paso 3 / Paso 4 prompts, their reads, the result print and the AVISO block; delete the three output lines for the removed module from the calibration.txt `lines` list. The threshold/hyst print, the "banda LDR sensor=..." print, the dry-run branch, apply_ldr + config write, the calibration.txt write, "calibrado" and the final device.py deploy call all stay.

6. tests/test_pins.py: `_by_role` returns {"adc": ..., "pir": ...} (any digital sensor is the PIR). Assert adc pin == p.LDR, pir pin == p.PIR, light pin == p.LIGHT_SALA, no null pins, len(config sensors) == 2, the set of uppercase names in dir(p) equals exactly {VARIANT, CHIP_ID_SHA256, BOARD, LDR, PIR, LIGHT_SALA, ADC_CHANNELS, GPIO_OK, AVOID, DLABEL} (this replaces the hasattr checks for the old HC-SR04 constants and covers the removed one without naming it), DLABEL == {5: "D1", 13: "D7"}, and gpios = [p.PIR, p.LIGHT_SALA] unique, in GPIO_OK, not in AVOID, in DLABEL; 12 and 14 are in GPIO_OK and not in DLABEL (free). Update the "three GPIOs" comment. Leave test_variant_matches_chip_id and test_chip_id_digest_matches unchanged.

7. tests/test_firmware_loop.py: `sensor_ids(cfg)` returns (adc id, PIR id); `levels(cfg)` returns (dark, on, off) with on = float(threshold of the PIR trigger) and off = 0.0; `build_fake(app, cfg, dark, motion)` builds {ldr: FakeSensor(dark), pir: FakeSensor(motion)}. Update every call site (grep `levels(`, `build_fake(`, `sensor_ids(` and `drivers[hc]`): unpack `dark, on, off = levels(...)`, pass `on` where the old active value went and `off` where the old clear value went, `drivers[pir].value = off` where the old trigger went away, and reword those comments to motion. In test_digital_driver_invert keep every stub-pin assertion, but replace the final real-config lookup with an inline synthetic entry (id 9, room_id 1, driver "digital", pin 12, params {"invert": true}) passed to drivers.make(), asserting it builds a Digital that reads 1.0 for pin 0 and 0.0 for pin 1. Keep the REGISTRY assertion {"adc", "digital", "hcsr04"} and the synthetic hcsr04 null-echo check.

8. tests/test_calibrate.py: delete the hand-check test; in test_engine_follows_calibrated_document use the single digital sensor as pir (assert exactly one digital sensor) and replace each old trigger value with the PIR value at the same step (dark + pir 1 -> (True, "auto:trigger"); band value + pir 1 stays on; bright + pir 0 -> off; bright + pir 1 stays off), with Spanish comments about movimiento. In test_cli_help_and_board_code_uses_pins also assert "Paso 3" and "Paso 4" are not in the source. Add test_main_writes_the_ldr_band_and_deploys (the behaviors above): copy the real config to tmp_path and monkeypatch cal.CONFIG to it and cal.CALIBRATION_TXT to tmp_path / "calibration.txt"; monkeypatch cal._wait to a no-op, cal.read_a0_raw to return [300] * 16, cal.read_ldr to return [8000] * 10, [9000] * 10, [40000] * 10 on its first, second and third calls, cal.load_pins to a types.SimpleNamespace(VARIANT="ESP8266EX", BOARD="NodeMCU", LDR=0, LIGHT_SALA=5), and cal.subprocess.call to a recorder returning 0; then main([]) returns 0, capsys shows the three lines above, the tmp config's require condition for sensor 1 is (24000, 8000), the calibration.txt keys are exactly the eleven listed above, and the recorder saw one argv ending in "deploy". Add a dry-run twin: main(["--dry-run"]) returns 0, prints "dry-run: nada escrito", leaves the tmp config byte-identical, writes no calibration.txt and never calls the recorder. Never let the test touch the real shared/sala_config.json or docs/evidence/calibration.txt.

Commit when the verify passes, staging exactly these eight files: `feat(261208-jvs): drop sensor 3 from the config, pin map, engine cases and calibration tool` with a body line saying the commit also records the calibrated LDR band (14677 / 3490) written by tools/calibrate.py. No Co-Authored-By line.
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest tests/test_engine.py tests/test_firmware_loop.py tests/test_pins.py tests/test_calibrate.py -q && { git grep -n -i -e 'obst' -e 'LM393' -e 'infrarroj' -e 'hand_straddles' -- firmware shared tools/calibrate.py tests/test_pins.py tests/test_firmware_loop.py tests/test_calibrate.py; test $? -eq 1; }</automated>
  </verify>
  <done>The four test modules pass (including the new calibrate main() tests and the unchanged chip-id digest test); the gate finds nothing in the Task 1 files; shared/sala_config.json still has threshold 14677 / hyst 3490; one commit with exactly the eight files and no Co-Authored-By line.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: simulator, demo history, seed and backend tests follow the two-sensor Sala</name>
  <files>tools/simulator.py, backend/app/demo_history.py, backend/app/seed.py, tests/test_sync.py, tests/test_models.py, tests/test_reasons.py, tests/test_alerts.py, tests/test_sensor_settings.py, tests/test_dashboard.py, tests/test_history.py, tests/test_records.py, tests/test_auth.py</files>
  <precondition>PostgreSQL is running and TEST_DATABASE_URL is defined (the backend tests already depend on it); Task 1 is committed.</precondition>
  <behavior>
    - sim_values(cfg, 0.0 / 12.0 / 20.0, 40.0) returns exactly keys {1, 2}; sensor 1 is 0.5x the config's require threshold at t=0 and 1.5x at t=20 (pytest.approx); the PIR is 1.0 at t=0 and 0.0 at t=12 and t=20
    - A fresh seed has sensors {1, 2}, no sensor 3, rules [("require", 0), ("trigger", 0)], drivers {"adc", "digital"}
    - reason_text for dark + movimiento 1 == "Auto: luminosidad N < umbral T y movimiento 1 = umbral 1"; idle lists "(movimiento 0 ≠ umbral 1)"; missing values list "(movimiento — ≠ umbral 1)"
  </behavior>
  <action>
Make the remaining runtime producers and every backend test match the two-sensor Sala (per DEC-12) without weakening what each test checks. Locate edits with grep and read only the surrounding lines of the long test files.

1. tools/simulator.py: no logic change. Reword the sim_values docstring so the digital line reads: the k-th digital sensor by id is 1.0 during quarter (k mod 4) of each period, else 0.0 (the PIR, the only digital sensor in the current config, takes quarter 0).

2. backend/app/demo_history.py: no logic change (the random stream is unchanged because the rank-above-zero branch never runs with one digital sensor). Reword the _candidate docstring: digital_rank is the sensor's ordinal among digital sensors by id; the first (the PIR) gets the evening presence profile, any later digital sensor (none in the current config) a rare 0/1 profile.

3. backend/app/seed.py: no functional change; reword the VALID_RANGE_BY_DRIVER comment so digital sensors (the PIR) use 0..1 and hcsr04 (still supported) uses params.max_cm.

4. Tests, retargeted (run the nine modules and fix every failure):
   - tests/test_sync.py: the parsed readings set becomes {1, 2}; test_sim_values_follow_the_config_thresholds reads the require threshold of sensor 1 from the config instead of the hardcoded 16000 and asserts the behaviors above (this also fixes the failure caused by the calibrated band).
   - tests/test_models.py: replace the sensor 3 assertions with `s.get(Sensor, 3) is None`; rules order [("require", 0), ("trigger", 0)]; test_seed_is_idempotent expects 2 rules and 2 sensors.
   - tests/test_reasons.py: drop the third sensor id and its threshold alias; TRIG0 = the single trigger (unpack one element); sensors(lum, mov) only. Expected texts: trigger "Auto: luminosidad %d < umbral %d y movimiento 1 = umbral 1"; idle "Auto: ningún disparador activo (movimiento 0 ≠ umbral 1)"; missing "Auto: ningún disparador activo (movimiento — ≠ umbral 1)". Keep first-position-wins coverage in test_first_trigger_by_position_wins_when_several_hold with an inline room: the real require rule, then trigger position 0 on a synthetic sensor 9 named "Puerta" (op ==, threshold 1, hysteresis 0) and position 1 on sensor 2, plus a sensors dict that adds sensor 9; with both at 1 the text contains "puerta" and not "movimiento"; with puerta 0 and movimiento 1 it equals the movimiento text. The hysteresis-band and every-code tests just drop the removed keyword argument.
   - tests/test_alerts.py: the stale tests move to sensor 2: the first one syncs [sensor 1, sensor 2] once, then only sensor 1 during the silence, expects one stale row for sensor 2 with "Movimiento" in the message, and resolves with a sensor 2 reading; the never-reported test expects [1, 2]; the disabled-sensor test disables/enables sensor 2 and syncs only sensor 1. In test_status_filters the resolved alert uses room_id=1 instead of sensor 3. In test_one_active_alert_per_type_and_source set limits on sensor 2 (0..100) instead of 3 and send the 5000.0 reading to sensor 2, expecting active sources [1, 2]. In test_equal_timestamps_are_listed_by_id_descending the three alerts are sensor 1, sensor 2 and sensor 1 with type "sensor_stale" (a different type/source pair, so the partial unique index of active alerts still holds next to the older room alert). The seed test drops the sensor 3 range line and asserts sensor 3 is absent.
   - tests/test_auth.py:166: len(body["sensors"]) == 2.
   - tests/test_dashboard.py: the last_value map and expected value_text drop id 3 ({1: "12000", 2: "1"}); the snapshot sensor ids become [1, 2].
   - tests/test_sensor_settings.py: the order check asserts sensor-1 before sensor-2 and that 'id="sensor-3"' is absent; the loop over sensor ids becomes (1, 2).
   - tests/test_history.py: the sparser-step loop runs over (1, 2); the charts page expects payload ids [1, 2], by_id[1]["points"] == [], by_id[2]["unit"] == "" (null unit shows empty) and "Sin datos en este rango" exactly once; the report test expects sensor ids [1, 2] and keeps both halves of its point: call history.report once before giving sensor 2 the unit "s" and assert sensor 2's unit is "" (null unit hidden), then set "s" and assert it is shown while sensor 1's "raw" stays hidden.
   - tests/test_records.py: in test_null_unknown_and_disabled_sensors_store_nothing_and_sim_is_marked send the sim reading to sensor 1 (value 1000.0; sensor 2 is disabled there) and expect [(1, "sim")]; the pure-function fixture maps {2: "Movimiento"} and expects "Sensor Movimiento editado (ana)" for sensor_id=2.

Commit when the verify passes, staging exactly these twelve files: `feat(261208-jvs): simulator, demo history and backend tests follow the two-sensor Sala`. No Co-Authored-By line.
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest tests/test_sync.py tests/test_models.py tests/test_reasons.py tests/test_alerts.py tests/test_sensor_settings.py tests/test_dashboard.py tests/test_history.py tests/test_records.py tests/test_auth.py -q && { git grep -n -i -e 'obst' -e 'LM393' -e 'infrarroj' -e 'hand_straddles' -- backend tools/simulator.py tests ':!tests/test_design_artifacts.py'; test $? -eq 1; }</automated>
  </verify>
  <done>All nine modules pass (test_history::test_demo_history_fills_the_history_page_labelled_simulado may fail only for its known clock reason; note it, do not chase it); no assertion was deleted without an equivalent replacement; the gate finds nothing; one commit with exactly the twelve files and no Co-Authored-By line.</done>
</task>

<task type="auto">
  <name>Task 3: design artifacts, contract and DEC-12, full suite, then deploy to the board and confirm it boots</name>
  <files>tools/design_artifacts.py, tests/test_design_artifacts.py, docs/diseno/pines.md, docs/diseno/conexiones.mmd, docs/diseno/planta-sala.svg, docs/diseno/componentes.md, docs/diseno/flujo.mmd, docs/contract.md, docs/decisiones.md</files>
  <precondition>Tasks 1 and 2 are committed; the board is attached (`test -e /dev/cu.usbserial-0001`) and no other process holds the port (`lsof /dev/cu.usbserial-0001` prints nothing). If the board is missing or busy, finish steps 1-6 and report the deploy as blocked instead of improvising.</precondition>
  <reversibility rating="reversible">The deploy only overwrites the eight firmware modules, sala_config.json and main.py on the board with committed files; the previous firmware is recoverable from commit 194b3cb with the same command. device_config.json and calibration.txt on the board are not written.</reversibility>
  <action>
1. tools/design_artifacts.py: run `git checkout 910b278~1 -- tools/design_artifacts.py` to restore the pre-DEC-11 file (only the IR hunks of 910b278 touched it since; confirm with `git diff HEAD -- tools/design_artifacts.py` that the diff is exactly the reverse of those hunks). Then regenerate with `uv run python tools/design_artifacts.py`; docs/diseno/er.mmd must come out unchanged (no model change), and pines.md, conexiones.mmd and planta-sala.svg must list only Luminosidad, Movimiento and Luz Sala.

2. tests/test_design_artifacts.py: `_with_pins` takes ldr, pir, trig, echo and light (drop the removed role and its docstring line). Expected rows become ["Luminosidad", "Movimiento", "Luz Sala"] (and with "Luz Cocina" appended in the ordering test). The null-pin test drops the removed-sensor assertions; `chosen` uses ldr=0, pir=4, light=16; the one-null case is pir=None with Movimiento "propuesto" and Luz Sala "confirmado". The PinConflict case becomes pir=5, light=5 matching "El GPIO 5 está asignado a Movimiento y a Luz Sala". The ADC-channel test uses ldr=0, pir=0, light=5. Rename the connection-diagram test to test_the_connection_diagram_has_the_rails_and_the_pir_on_vin: with the real config the LDR node hangs from r3v3, the PIR (HC-SR501) node from rvin, and there is no divider note; keep the per-row GPIO loop. The hcsr04 synthetic test expects ["Luminosidad", "Movimiento", "Distancia (TRIG)", "Distancia (ECHO)", "Luz Sala"] and the divider note. The pin table has the header plus three rows (count 4). The floor-plan names are Luminosidad, Movimiento, Sala, frente abierto, sin escala. The component-list required parts become ESP8266MOD, LDR, HC-SR501, 1 kΩ, 100 kΩ, PostgreSQL 18, hotspot.

3. docs/diseno/componentes.md (hand-written): delete the table row of the removed module; in the PIR row the Función cell says it is the trigger of the rule (oscuro Y movimiento, DEC-12) instead of "uno de los disparadores". The `[[PENDIENTE: valor usado en la maqueta]]` markers in other rows stay.

4. docs/diseno/flujo.mmd (hand-written): the sensors node lists "Sensores: LDR, PIR HC-SR501".

5. docs/contract.md: keep the `invert` row of the params table (the driver still supports it) but reword its description to: `true` invierte el nivel leído, para salidas activas en bajo; así 1 = detectado (sin uso en la configuración actual). In the response config example delete the sensor 3 object (fix the comma after sensor 2) and make the trigger list only {"sensor_id": 2, "op": "==", "threshold": 1, "hyst": 0}. In the request example delete the sensor 3 reading line (fix the trailing comma). Leave the example's 16000 / 4000 band (test_contract compares key sets, not values). Run `uv run pytest tests/test_contract.py -q`.

6. docs/decisiones.md: under DEC-11 add one line "- **Estado:** reemplazada por DEC-12 (2026-12-08)." after its Reversibilidad line. Append "## DEC-12 Se retira el módulo IR de obstáculos: la Sala queda con LDR y PIR" after DEC-11, same field layout (Fecha 2026-12-08, Contexto, Decisión, Consecuencias, Evidencia, Reversibilidad), in Spanish. Contexto: the module of DEC-11 never detected anything; with a hand in front and the potentiometer turned the board read 1 in 90 of 90 samples (state it as the user reported it), and the calibration of 2026-12-08 recorded obstaculo_ok=no. Decisión: sensor 3 «Obstáculo» is removed from the config, the pin map, the engine cases, the calibration tool and the design documents; the Sala keeps Luminosidad (LDR, A0, sensor 1) and Movimiento (PIR, D7 / GPIO13, sensor 2); the rule is «oscuro Y movimiento»: require luminosidad < umbral with its hysteresis (the calibrated band is unchanged) and the only trigger is movimiento == 1; DEC-11 is superseded; the Digital `invert` parameter and the Hcsr04 driver stay in firmware/drivers.py without use. Consecuencias: D5 (GPIO14) and D6 (GPIO12) are free, so D2, D5 and D6 are the free outputs; tools/calibrate.py loses steps 3 and 4 and its calibration.txt loses the three lines of the module (docs/evidence/calibration.txt of 2026-12-08 keeps them because it records that run); the light only turns on with motion in the dark, so after a cold boot the rule waits for the 60 s PIR warm-up; the board receives the new firmware and configuration with tools/device.py deploy without copying device_config.json (its network configuration stays on the board); the casa database is not reseeded by this change, so until a `seed --reset` the app keeps listing «Obstáculo» and may open a sensor-without-data alert for it; earlier test records keep what ran on their date. Evidencia: the pytest run of this task, the regenerated docs/diseno/pines.md and the deploy output recorded in the SUMMARY of quick task 261208-jvs. Reversibilidad: reversible (configuration and documents; the drivers are kept).

7. Run the full suite `uv run pytest -q` and fix anything still red (only the known clock-dependent history test may fail; note it, do not chase it). Commit, staging exactly these nine files: `docs(261208-jvs): design artifacts, contract and DEC-12 for the two-sensor Sala`. No Co-Authored-By line.

8. Deploy safety check (the board must not lose calibration.txt or device_config.json). Use PORT=/dev/cu.usbserial-0001 and never read firmware/device_config.json or .env.
   a. Read tools/device.py (cmd_deploy, stale_code, MODULES, PLAIN, device_config_path) and confirm the planning facts above. If the code would write or remove calibration.txt, or remove anything other than the eight `<module>.mpy` names, STOP: do not deploy, report it.
   b. Record the board's root listing: `uv run mpremote connect /dev/cu.usbserial-0001 fs ls :` (note whether calibration.txt and device_config.json exist and their sizes).
   c. Compare the band the board runs now with the laptop: `uv run mpremote connect /dev/cu.usbserial-0001 exec` with a one-liner that loads sala_config.json on the board and prints only 'PRE', its version and the require threshold and hyst. If version, threshold or hyst differ from shared/sala_config.json (version 1, 14677, 3490), STOP and report: the deploy would replace a band the laptop does not have.
   d. Dry run: `DEVICE_CONFIG=/nonexistent/device_config.json MPREMOTE_PORT=/dev/cu.usbserial-0001 uv run python tools/device.py --dry-run deploy`. The printed `mpremote:` line must contain shared/sala_config.json, firmware/pins.py and shared/engine_cases.py, and must NOT contain device_config or calibration. If it does, STOP and report.
   e. Deploy: `DEVICE_CONFIG=/nonexistent/device_config.json MPREMOTE_PORT=/dev/cu.usbserial-0001 uv run python tools/device.py deploy` (the user's command plus the DEVICE_CONFIG override, which skips the device_config.json copy without reading the local file). It must exit 0. If it fails, report the output; do not retry with other options.
   f. After: repeat the fs ls; calibration.txt (if it existed) and device_config.json must still be there with the same sizes. Run the automated board check of the verify block, then `MPREMOTE_PORT=/dev/cu.usbserial-0001 uv run python tools/device.py engine-cases` (must print "engine cases OK"), then `MPREMOTE_PORT=/dev/cu.usbserial-0001 uv run python tools/device.py watch 20` (must show the app starting with no Traceback; it resets the board at the end so main.py runs again). Serial output never carries the token (D-13); do not paste Wi-Fi SSIDs or IPs into the SUMMARY beyond what is needed.
   Nothing from step 8 is committed.
  </action>
  <verify>
    <automated>cd /Users/diegoalba/Documents/home-automation-hw-py && uv run pytest -q && { git grep -n -i -e 'obst' -e 'LM393' -e 'infrarroj' -e 'hand_straddles' -- firmware shared tools backend tests docs/contract.md docs/diseno; test $? -eq 1; } && uv run mpremote connect /dev/cu.usbserial-0001 exec "import json,pins;c=json.load(open('sala_config.json'));a=c['rooms'][0]['auto'];r=a['require'][0];print('CHK',[s['id'] for s in c['sensors']],[t['sensor_id'] for t in a['trigger']],r['threshold'],r['hyst'],len([n for n in dir(pins) if n.isupper() and n not in ('VARIANT','CHIP_ID_SHA256','BOARD','LDR','PIR','LIGHT_SALA','ADC_CHANNELS','GPIO_OK','AVOID','DLABEL')]))" | grep -F "CHK [1, 2] [2] 14677 3490 0"</automated>
  </verify>
  <done>Full suite green (known clock flake excepted and noted; if it is the only failure, run the gate and the board check separately); docs/diseno regenerated with er.mmd unchanged; DEC-12 present and DEC-11 marked superseded; one commit with the nine files and no Co-Authored-By line; the board check prints "CHK [1, 2] [2] 14677 3490 0", engine-cases prints "engine cases OK", the 20 s watch has no Traceback, and calibration.txt / device_config.json on the board are unchanged in presence and size. If any STOP condition in step 8 fired, the deploy was not run and the SUMMARY says why.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| laptop -> board over USB serial (mpremote) | the deploy overwrites files on the board's flash; the board holds its network config and token in device_config.json |
| `.env` / firmware/device_config.json -> transcript | secret-bearing files that commands could echo into the transcript and SUMMARY |
| backend casa database -> board config sync | the DB keeps the old three-sensor seed (no reseed); a newer server version would push its auto rules to the board |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-jvs-01 | Tampering | tools/device.py deploy vs board device_config.json | high | mitigate | DEVICE_CONFIG=/nonexistent/device_config.json makes cmd_deploy skip the device_config copy; the dry-run argv is checked for no device_config and no calibration; fs ls before/after compares presence and size |
| T-jvs-02 | Tampering | board sala_config.json calibrated band | medium | mitigate | Step 8c compares the board's version/threshold/hyst with shared/sala_config.json and stops on any difference; the automated board check asserts 14677 / 3490 after the deploy |
| T-jvs-03 | Information disclosure | secrets during checks | high | mitigate | firmware/device_config.json and .env are never read (git grep only scans tracked files; DEVICE_CONFIG points at a missing path); board one-liners print only sensor ids, trigger ids, the band and a count; serial output carries no token (D-13) |
| T-jvs-04 | Denial of service | board fails to boot after the deploy | medium | mitigate | Laptop suite plus the board's engine-cases run and a 20 s watch before closing; on failure, report the output (previous firmware recoverable from 194b3cb with the same command) |
| T-jvs-05 | Tampering | casa DB still seeded with three sensors | low | accept | The user chose no reseed; a trigger on a sensor that never reports stays inactive in the engine; DEC-12 and the SUMMARY tell the user a `seed --reset` aligns the DB |
| T-jvs-06 | Repudiation | commits pulling in unrelated files | low | mitigate | Each task stages its files by explicit path; no `git add -A`; no attribution trailer |
</threat_model>

<verification>
<!-- planner-discipline-allow: obst -->
<!-- planner-discipline-allow: LM393 -->
<!-- planner-discipline-allow: infrarroj -->
<!-- planner-discipline-allow: hand_straddles -->
- `uv run pytest -q` passes (only tests/test_history.py::test_demo_history_fills_the_history_page_labelled_simulado may fail, for its known clock reason).
- `git grep -n -i -e 'obst' -e 'LM393' -e 'infrarroj' -e 'hand_straddles' -- firmware shared tools backend tests docs/contract.md docs/diseno` prints nothing and exits 1 (exit 128 is a broken command, not a pass).
- `git show --stat HEAD~2..HEAD` lists only files from this plan; no commit message contains Co-Authored-By.
- `git diff HEAD~3 -- docs/diseno/er.mmd` is empty and `uv run pytest tests/test_pins.py::test_chip_id_digest_matches -q` passes.
- The board check prints "CHK [1, 2] [2] 14677 3490 0", engine-cases prints "engine cases OK", and the watch shows no Traceback.
</verification>

<success_criteria>
- The removed module is gone from every live layer (config, pin map, engine cases, calibration tool, simulator/demo-history/seed comments, design docs, contract); the Sala rule is "oscuro Y movimiento" with the calibrated band intact.
- The Digital `invert` parameter and the Hcsr04 driver remain, still covered by tests through synthetic entries.
- DEC-12 recorded and DEC-11 marked superseded; three commits on master without attribution trailers.
- The board runs the two-sensor firmware and its device_config.json and calibration.txt were not written.
</success_criteria>

<output>
Create `.planning/quick/261208-jvs-remove-ir-obstacle-sensor/261208-jvs-SUMMARY.md` when done. Include: the three commit hashes, the full-suite result line, the deploy findings (what tools/device.py deploy writes, the DEVICE_CONFIG override and why, fs ls before/after for calibration.txt and device_config.json, the PRE and CHK lines, engine-cases and watch results), that the casa database was not reseeded (the app still lists Obstáculo until `seed --reset`), and the leftovers kept on purpose: docs/evidence/calibration.txt (untracked, still holds the three removed lines of the 2026-12-08 run), docs/pruebas history and older DEC entries, and .planning/phases/01-print-started-and-hotspot-proven/01-06-PLAN.md, whose must-haves still name the removed hand-check helper and HC-SR04 steps and need a revision before plan 01-06 is verified.
</output>
