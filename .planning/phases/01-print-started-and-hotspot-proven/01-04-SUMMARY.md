---
phase: 01-print-started-and-hotspot-proven
plan: 04
subsystem: firmware
tags: [esp8266, micropython, adc, deploy, mpremote, token, contract]

requires:
  - phase: 01-02
    provides: firmware tree (app, net, drivers, httpmini), tools/device.py, firmware test harness
  - phase: 01-03
    provides: PostgreSQL schema, contract document, decision log, seed
provides:
  - ESP8266 single-channel ADC driver (ADC(<config channel>), channel 0 only, no attenuation API)
  - tools/device.py compile, SHIP-selected one-call deploy with stale same-named file removal, and token [--check]
  - connect_known with the factory access point off and the DHCP host name set to the device id
  - memgc= (free heap right after gc.collect()) and trailing vals= on the ctl serial line, 160 MHz in run()
  - device id casa-sala across example config, seed, tests and contract
  - config document and contract without the atten parameter; DEC-07 and test rows F1-04-1..9
affects: [01-05 flash and hotspot proof, 01-06 breadboard and calibration, phase 2 backend seed]

actuals:
  tokens: 12900
  tasks: 3
  commits: 3

tech-stack:
  added: []
  patterns:
    - "Laptop fake that models the real port (ESP8266 ADC: one positional int, no ATTN_*) so an ESP32-only call fails in tests"
    - "Deploy ships one format and removes same-named files of the other in the same single mpremote call"
    - "Secrets never printed: token tool writes two git-ignored files and prints key names only"

key-files:
  created:
    - docs/pruebas/01-04.md
    - docs/evidence/01-04-pytest.txt
  modified:
    - firmware/drivers.py
    - firmware/net.py
    - firmware/app.py
    - firmware/device_config.example.json
    - shared/sala_config.json
    - tools/device.py
    - tests/test_firmware_loop.py
    - tests/test_device_tool.py
    - tests/test_models.py
    - backend/app/seed.py
    - docs/contract.md
    - docs/decisiones.md

key-decisions:
  - "Compiler route c (user reply 'c'): no compiler, SHIP = py, Plan 01-05 memory gate decides; keeps the 'no compile toolchain' constraint (DEC-07)"
  - "Device id is the chip-neutral casa-sala, also the DHCP host name"
  - "One analog sensor per board (ESP8266 has only A0); contract and DEC-07 state the limit and the single free output D2/GPIO4 under the AVOID rules"
  - "No hardware watchdog in Phase 1 (fixed 5 s timeout would reset the board after Ctrl-C)"

patterns-established:
  - "stale_code(ext): one-line MicroPython snippet that removes existing <module>.<ext> files before copying the other format"
  - "Task commits touch only the files of that task; docs and evidence land in the last task commit"

requirements-completed: [DEV-01, MAQ-04, DATA-03]

coverage:
  - id: D1
    description: "Analog driver builds ADC(<config channel>), accepts only channel 0 and uses no attenuation API, proven on a port-faithful fake"
    requirement: DEV-01
    verification:
      - kind: unit
        ref: "tests/test_firmware_loop.py#test_adc_driver_uses_channel_0_only"
        status: pass
    human_judgment: false
  - id: D2
    description: "tools/device.py deploy ships .py (route c) or .mpy in one mpremote call that removes same-named files of the other format; compile exits 4 without a compiler"
    requirement: DEV-01
    verification:
      - kind: unit
        ref: "tests/test_device_tool.py#test_deploy_ships_py_and_removes_stale_mpy"
        status: pass
      - kind: unit
        ref: "tests/test_device_tool.py#test_deploy_ships_mpy_and_removes_stale_py"
        status: pass
      - kind: unit
        ref: "tests/test_device_tool.py#test_compile_without_mpy_cross_exits_4"
        status: pass
    human_judgment: false
  - id: D3
    description: "connect_known turns the factory access point off and sets the host name; behavior on the real board is checked in Plan 01-05"
    requirement: MAQ-04
    verification:
      - kind: unit
        ref: "tests/test_firmware_loop.py#test_connect_known_turns_ap_off_and_sets_hostname"
        status: pass
    human_judgment: true
    rationale: "The fake proves the calls; that the real ESP8266 radio ends with ap False is only observable on the board (Plan 01-05)"
  - id: D4
    description: "ctl status line carries memgc= and trailing vals=; gc.collect() after every sync; control loop still never awaits the network"
    requirement: DEV-01
    verification:
      - kind: integration
        ref: "tests/test_firmware_loop.py#test_net_task_reports_to_real_backend"
        status: pass
      - kind: unit
        ref: "tests/test_firmware_loop.py#test_control_loop_never_awaits_network"
        status: pass
    human_judgment: false
  - id: D5
    description: "Token tool writes one fresh token into the device config and the env file without printing it; --check prints key names only"
    requirement: MAQ-04
    verification:
      - kind: unit
        ref: "tests/test_device_tool.py#test_token_writes_both_files_without_printing"
        status: pass
      - kind: unit
        ref: "tests/test_device_tool.py#test_token_check_and_missing_env_file"
        status: pass
    human_judgment: false
  - id: D6
    description: "Device id casa-sala in example config, seed, tests and contract; config document and contract without atten; DEC-07 recorded; full suite passes"
    requirement: DATA-03
    verification:
      - kind: unit
        ref: "tests/test_models.py#test_seed_sala"
        status: pass
      - kind: unit
        ref: "tests/test_contract.py"
        status: pass
      - kind: other
        ref: "uv run pytest -q -rs (70 passed, 0 skipped)"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-11-15
status: complete
plan_head_before: 6e91b9b4de164806bbfae506fcedaeb89344bf67
commits: 3
---

# Phase 01 Plan 04: ESP8266 Port on the Laptop Summary

**ESP8266-correct firmware, deploy tool and contract: single-channel ADC driver, `.py` deploy that removes stale `.mpy` (route c, no compiler), AP-off join as `casa-sala` with `memgc=`/`vals=` serial fields, and a token tool that never prints the secret.**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-11-15T19:14:00Z (approx.)
- **Completed:** 2026-11-15T19:26:00Z (approx.)
- **Tasks:** 4 (Task 1 was the user's compiler decision, answered "c" before this run; Tasks 2-4 executed)
- **Files modified:** 14 (+ the git-ignored `firmware/bin/mpy-cross.txt`)

## Accomplishments

- `firmware/drivers.py` builds the analog sensor as `ADC(pin)` with the channel from the config document, refuses anything but channel 0 with a Spanish error, and no longer touches any attenuation API. A fake `machine.ADC` that models the real port (one positional int, no `ATTN_*`, no keywords) now guards against ESP32-only calls.
- `tools/device.py`: `MODULES`/`PLAIN`/`SHIP`, `compile` (exit 4 `falta mpy-cross` without a 1.29.0 compiler), a one-call `deploy` whose leading `exec` removes the same-named files of the other format, and `token [--check]`.
- `firmware/net.py` turns the factory access point off, sets the host name, and prints `net ok <ssid> <ip> ap False`; `firmware/app.py` collects after every sync, reports `memgc=` and a trailing `vals=<dict>`, and sets 160 MHz in `run()`. No watchdog anywhere in `firmware/`.
- Device id is `casa-sala` in the example config, seed, tests and contract; the config document and contract no longer carry `atten`, define the ADC `pin` as channel 0 (A0) and state the one-analog-sensor limit.
- DEC-07 records the board change, route c, the single free output D2/GPIO4, and the `seed --reset` follow-up for Plan 01-05. Rows F1-04-1..9 are all `Pasa`; the full suite is 70 passed, none skipped.

## Task Commits

1. **Task 1: Compiler route decision** - no commit (zero-file decision gate; user answered "c": no compiler, `firmware/bin/mpy-cross.txt` holds `ruta=c` and `compilador=ninguno`, git-ignored)
2. **Task 2: Tracer, ESP8266 build path (driver, compile, deploy)** - `04b967a` (feat)
3. **Task 3: AP off, hostname, memgc/vals, 160 MHz, token tool, casa-sala** - `0395c69` (feat)
4. **Task 4: Config, contract, DEC-07, test rows, full suite** - `72cfd90` (docs)

**Plan metadata:** committed with this SUMMARY (docs: complete plan)

## Files Created/Modified

- `firmware/drivers.py` - ESP8266 `Adc` on `ADC(pin)`, channel 0 only
- `firmware/net.py` - `connect_known(networks, per_net_s, hostname)`, `_ap_active()`, AP off
- `firmware/app.py` - `mem_gc_min`, `_note_heap`, `memgc=`/`vals=` on the `ctl` line, hostname pass-through, 160 MHz
- `firmware/device_config.example.json`, `backend/app/seed.py` - device id `casa-sala`
- `shared/sala_config.json`, `docs/contract.md` - no `atten`, ADC channel semantics, ESP8266 wording
- `tools/device.py` - `compile`, new `deploy`, `token`, `ship_format`, `mpy_cross_path`, `stale_code`
- `tests/test_firmware_loop.py`, `tests/test_device_tool.py`, `tests/test_models.py` - port-faithful fakes and new tests
- `docs/decisiones.md` - DEC-07; `docs/pruebas/01-04.md`, `docs/evidence/01-04-pytest.txt` - rows and output

## Decisions Made

- Route c (no compiler) confirmed by the user, so the project constraint "no compile toolchain" holds and nothing was cloned, built or installed. `SHIP = "py"`; the Plan 01-05 memory gate (>= 10 KB for 5 minutes) decides and, if it fails, reopens this decision.
- `casa-sala` is the device id and DHCP host name, so a future board swap does not change identity.
- The existing `casa` database still holds the old device id; Plan 01-05 reseeds it with `seed --reset` right after generating the token (recorded in DEC-07).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `stale_code()` is a single-line comprehension, not a multi-line try/except**
- **Found during:** Task 2 (deploy dry-run test)
- **Issue:** A multi-line `exec` argument made the `mpremote:` dry-run line span several lines, so the test and any log reader could not take the whole call from one line (`shlex` "No closing quotation").
- **Fix:** `import os;[os.remove(f) for f in (...) if f in os.listdir()]`: same behavior (removes only existing files, no error on a clean board), one line.
- **Files modified:** tools/device.py
- **Verification:** `test_deploy_ships_py_and_removes_stale_mpy`, `test_deploy_ships_mpy_and_removes_stale_py`
- **Committed in:** 04b967a

**2. [Rule 2 - Missing critical] Extra test `test_memgc_is_minus_one_before_any_sync`**
- **Found during:** Task 3
- **Issue:** The plan states `memgc=-1` is printed before any sync but no test asserted it.
- **Fix:** Added a short test.
- **Files modified:** tests/test_firmware_loop.py
- **Committed in:** 0395c69

**3. [Rule 1 - Bug] Stale plan reference in error messages**
- **Found during:** Tasks 2-3
- **Issue:** The "ejecuta chip-id" messages in `drivers.py`, `app.py` and `device.py` named Plan 01-04, but chip-id now runs in Plan 01-05.
- **Fix:** Changed the references to Plan 01-05.
- **Committed in:** 04b967a, 0395c69

---

**Total deviations:** 3 auto-fixed (1 blocking, 1 missing critical, 1 bug)
**Impact on plan:** No scope creep; behavior matches the plan's `must_haves`.

## Issues Encountered

None. The `compile` path for routes a and b is implemented and dry-run tested but never executed against a real compiler, because route c was chosen.

## Known Stubs

None.

## Threat Flags

None. `tools/device.py token` writes a local secret into two git-ignored files, which the plan's threat model (T-04-01) already covers.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Ready for Plan 01-05: flash the standard ESP8266_GENERIC 1.29.0 image, write `firmware/pins.py` after `chip-id`, run `tools/device.py token`, reseed `casa` with `seed --reset`, deploy, and run the 5-minute memory gate on the `.py` sources (`memgc` >= 10240, no `MemoryError`).
- Risk carried forward: compiling about 30 KB of source on a 38 KB heap may raise `MemoryError` at import (A14). If the gate fails, reopen the compiler decision (route a or b) before trimming `app.py` diagnostics.
- `.claude/CLAUDE.md` still describes an ESP32 (follow-up for the user).

## Self-Check: PASSED

All 14 listed files exist; commits `04b967a`, `0395c69` and `72cfd90` are present; `uv run pytest -q -rs` reports 70 passed with nothing skipped; `git grep esp32-01` over code, tests and contract is empty; `git grep WDT -- firmware` is empty.

---
*Phase: 01-print-started-and-hotspot-proven*
*Completed: 2026-11-15*
