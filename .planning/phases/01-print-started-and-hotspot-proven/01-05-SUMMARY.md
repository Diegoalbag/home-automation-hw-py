---
phase: 01-print-started-and-hotspot-proven
plan: 05
subsystem: firmware
tags: [esp8266, micropython, flash, hotspot, pins, memory-gate, firewall, mpremote]

requires:
  - phase: 01-04
    provides: ESP8266 firmware port, SHIP-selected deploy, token tool, casa-sala device id
  - phase: 01-03
    provides: PostgreSQL schema, seed, decision log
provides:
  - esptool chip-id evidence written before any pin, with firmware/pins.py tied to it by sha256 (D-07)
  - Pin map in firmware/pins.py and shared/sala_config.json (LDR A0, PIR GPIO13, TRIG GPIO12, ECHO GPIO14, light GPIO5)
  - Real ESP8266 running MicroPython 1.29.0 with the firmware deployed in .py format (8 modules)
  - Board-over-real-phone-hotspot reachability evidence (MAQ-04), from the board's own IP
  - Engine cases, 5-minute memory gate and refused/black-holed backend runs on the real board
  - DEC-08 (macOS firewall off for the defense), test rows F1-05-1..14, casa database reseeded
affects: [01-06 breadboard and calibration, phase 2 live board, phase 4 defense]

actuals:
  tokens: 21000
  tasks: 3
  commits: 4

tech-stack:
  added: []
  patterns:
    - "Evidence ordered by content: pins.py carries the sha256 of chip-id.txt and a test recomputes it"
    - "Raw board captures committed with the Wi-Fi name replaced by <ssid>; passwords and token never printed"
    - "Memory capture starts with a Wi-Fi disconnect so the join, ap False and 5 minutes of memgc are in one file"

key-files:
  created:
    - firmware/pins.py
    - tests/test_pins.py
    - docs/evidence/chip-id.txt
    - docs/evidence/flash.txt
    - docs/evidence/hotspot.txt
    - docs/evidence/board-runs.txt
    - docs/evidence/01-05-pytest.txt
    - docs/pruebas/01-05.md
  modified:
    - shared/sala_config.json
    - docs/decisiones.md
    - docs/diseno/pines.md
    - tests/test_design_artifacts.py

key-decisions:
  - "User chose option a: back up the 4 MB flash, then erase and flash MicroPython 1.29.0"
  - "DEC-08: macOS firewall off for the defense (State = 0), chosen by the user; the allow-rule path was not tested"
  - "Compiler route c held: the .py sources pass the memory gate (memgc 13328 >= 10240), so DEC-07 is not reopened"

patterns-established:
  - "Deferred-items file in the phase directory for out-of-scope findings"

requirements-completed: [MAQ-04, DEV-01, DATA-03]

coverage:
  - id: D1
    description: "chip-id ran first; pins.py holds its sha256 and VARIANT; pins in pins.py and the config agree and follow the ESP8266 rules"
    requirement: MAQ-04
    verification:
      - kind: unit
        ref: "tests/test_pins.py"
        status: pass
    human_judgment: false
  - id: D2
    description: "Board runs MicroPython 1.29.0 from the checked image, with the previous firmware backed up; 8 modules deployed as .py with no stale .mpy"
    requirement: MAQ-04
    verification:
      - kind: integration
        ref: "docs/evidence/flash.txt"
        status: pass
    human_judgment: false
  - id: D3
    description: "Board reaches /ping on the laptop over the real phone hotspot from resets, counted from the board's own IP (10.243.121.146), none from loopback or the laptop"
    requirement: MAQ-04
    verification:
      - kind: integration
        ref: "docs/evidence/hotspot.txt (device_ping_200=5)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Same engine_cases.py passes on the board; memgc stays at 13 KB or more for 5 minutes with the factory access point off"
    requirement: DEV-01
    verification:
      - kind: integration
        ref: "docs/evidence/board-runs.txt (casos, memoria)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Refused and black-holed backends do not stall the control loop (max_gap_ms 151, gap_max 149, ticks keep rising)"
    requirement: DEV-01
    verification:
      - kind: integration
        ref: "docs/evidence/board-runs.txt (rechazado, inalcanzable)"
        status: pass
    human_judgment: false
  - id: D6
    description: "casa database reseeded: only device casa-sala with the sha256 of the new DEVICE_TOKEN; full suite passes"
    requirement: DATA-03
    verification:
      - kind: unit
        ref: "uv run pytest -q -rs (404 passed, 0 skipped)"
        status: pass
    human_judgment: false
  - id: D7
    description: "Power-cycle (not mpremote reset) boots and the phone-browser reach of the dashboard are not covered here"
    requirement: MAQ-04
    verification: []
    human_judgment: true
    rationale: "Plan 01-06's gated session does true USB power cycles and the phone check; mpremote reset is only a stand-in"

duration: 2 sessions (2026-12-07 evening, 2026-12-08 morning)
completed: 2026-12-08
status: complete
plan_head_before: ece4afdd5e787deecfac7104964f161bf1e774c8
commits: 4
---

# Phase 01 Plan 05: Real ESP8266 on the Phone Hotspot Summary

**The real ESP8266 is identified before any pin exists, flashed with MicroPython 1.29.0 (previous firmware backed up), runs the firmware as .py sources with 13 KB free heap for 5 minutes, passes the shared engine cases, and reaches the laptop's `/ping` over the real phone hotspot from resets, with the firewall off by the user's choice (DEC-08).**

## Performance

- **Duration:** two sessions. Hardware and hotspot work was blocked for a while on a network mismatch (see Issues Encountered).
- **Tasks:** 3 (Task 1 was the user's decision, answered before this run; Tasks 2 and 3 executed)
- **Files modified:** 12 tracked files, plus the git-ignored backup, image and device config

## Accomplishments

- `esptool chip-id` ran first and gave `ESP8266EX`. `firmware/pins.py` records its sha256 (`bf5de279...303b`) and `tests/test_pins.py` recomputes it, so the pin map can only come from that output.
- Pins: LDR on A0 (channel 0), PIR D7/GPIO13, HC-SR04 TRIG D6/GPIO12 and ECHO D5/GPIO14, light D1/GPIO5. The user confirmed the NodeMCU silkscreen labels. `shared/sala_config.json` carries the same numbers with no null pin left.
- Flash: option a. A 4,194,304-byte backup (sha256 `bac24d68...a980`, git-ignored) was taken, then erase and write of the image whose sha256 matched the researched `94bfdf94...c551`. The board answers `esp8266 (1, 29, 0)`, 36768 bytes free at boot.
- Token generated, `casa` database reseeded with `seed --reset` (only device `casa-sala`, hash of the new token), demo history added with `demo_history --hours 24` as the orchestrator asked.
- Deployed 8 `.py` modules, `main.py` and both configs, with no `.mpy` shadows. The factory access point is off on the real board (`ap False`).
- MAQ-04: three `mpremote reset` runs with uvicorn on `0.0.0.0:8000` gave 5 `GET /ping?dev=casa-sala` 200 lines, all from `10.243.121.146` (the board), none from loopback or the laptop (`10.243.121.49`), on the real phone hotspot.
- DEV-01 on the board: `engine cases OK`; the 5-minute capture shows 58 status lines, `net_ok=244`, `memgc=13328`, no `MemoryError`; refused backend `max_gap_ms=151` with `net_fail=19`; black-holed host gave 5 net failures while `ctl ticks=` rose (46, 91, 135, 179); one `set-host` restored the host and a new `/ping` arrived.

## Task Commits

1. **Task 1: Decision on erasing the firmware** - no commit (user answers: backup and erase, NodeMCU labels, firewall off, commits approved)
2. **Task 2: Tracer, chip-id, pins, flash, deploy, reseed, reachability** - `f0e3df7` (chip-id, pins, tests, flash evidence) and `5800832` (hotspot evidence)
3. **Task 3: Engine cases, memory gate, outage runs, DEC-08, test rows** - `e25ea98`
4. **Deferred-items log** - `7e5bf6e`

**Plan metadata:** committed with this SUMMARY (docs: complete plan)

## Files Created/Modified

- `firmware/pins.py`, `tests/test_pins.py`, `docs/evidence/chip-id.txt` - pin source tied to the chip-id by sha256
- `shared/sala_config.json` - the five pin values (edited in place, formatting kept)
- `docs/evidence/flash.txt`, `hotspot.txt`, `board-runs.txt`, `01-05-pytest.txt` - hardware and test evidence
- `docs/decisiones.md` - DEC-08; `docs/pruebas/01-05.md` - rows F1-05-1..14
- `docs/diseno/pines.md`, `tests/test_design_artifacts.py` - plan 03-03 files adjusted for real pins (see Deviations)

## Decisions Made

- Backup before erase (option a); the backup stays only on the laptop in `firmware/bin/` (git-ignored). The previous firmware can be restored with `uv run esptool --port <port> write-flash 0x0 firmware/bin/backup-original-4MB.bin`. The user may delete the backup after Phase 4.
- Firewall off for the defense (DEC-08), the user's choice. The allow-rule route was not tested.
- Route c stays: the memory gate passed on `.py` sources, so no compiler override is needed.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Plan 03-03 design test and generated file assumed null pins**
- **Found during:** Task 2 (full suite after writing the pins)
- **Issue:** `test_null_pins_show_the_proposal_and_set_pins_show_confirmed` read the real config and expected the "propuesto" status; the committed `docs/diseno/pines.md` also went stale.
- **Fix:** the test now builds an explicit all-null config with its own `_with_pins()` helper; `docs/diseno/pines.md` was regenerated with `tools/design_artifacts.py` (status now "confirmado"). Plan 03-03 is paused at its checkpoint, but its SUMMARY was not touched.
- **Files modified:** tests/test_design_artifacts.py, docs/diseno/pines.md
- **Commit:** f0e3df7

**2. [Rule 1 - Plan wording] Literal `esp8266 (1, 29, 0)` check**
- **Issue:** the board prints the version tuple with a fourth empty field, `(1, 29, 0, '')`, so the plan's grep could not match.
- **Fix:** flash.txt keeps the raw line and adds `platform_version_3=esp8266 (1, 29, 0)`, printed by the board with `version[:3]`.

**3. [Plan detail] Eight modules, not seven**
- `cfgstore.py` came in Phase 2, so the board holds 8 modules. The plan's check list names 7; I ran it with 8 (`deploy ok py 8`).

**4. [Plan detail] Backup baud and capture method**
- The 460800-baud `read-flash` failed with serial noise; the retry at 230400 completed (recorded in flash.txt).
- The plan's `device.py watch 300` cannot show `net ok ... ap False` when the board is already joined (the line prints only on a fresh join). The final memory capture runs `mpremote exec` with a Wi-Fi disconnect first, then `app.run()`, for 300 s. The first capture without it is also described in F1-05-6 (`memgc=13296`, `net_ok=249`).
- `shared/sala_config.json` was edited in place instead of rewritten with `json.dumps`, to keep its compact formatting.

**5. [Privacy] SSID redacted in board-runs.txt**
- The raw serial lines `net try` / `net ok` contain the hotspot name; the assembled evidence replaces it with `<ssid>`. A scan of every tracked and untracked file (outside `.gsd/` and `docs/documentacion/`) for the SSID found nothing.

**Total deviations:** 5 (1 blocking, 1 wording, 3 plan details). No scope creep.

## Issues Encountered

- **Network mismatch (resolved by the user).** The first reachability attempt ran on a home network whose 2.4 GHz and the laptop's network were different subnets (board `192.168.11.25`, laptop `192.168.12.23`); every `/ping` timed out. That run is not evidence and its partial file was deleted. The user then put the laptop and board on the real phone hotspot and the proof worked on the first try.
- **Clock-dependent test (deferred, then passed).** `tests/test_history.py::test_demo_history_fills_the_history_page_labelled_simulado` failed once at about 22:56 local time (the demo history is generated relative to now) and passed in the final run at 10:05. Logged in `deferred-items.md`; the fragility remains for Phase 3.
- `mem=` in the status line (before `gc.collect()`) reads about 9.6-13 KB, while `memgc=` reads 13.3 KB. The gate is on `memgc`, as specified.

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model. The board's HTTP/1.0 token traffic on the hotspot and the firewall being off are accepted and recorded (T-05-11, DEC-08).

## User Setup Required

None for this plan. Before the defense: confirm the firewall is still off (`socketfilterfw --getglobalstate` = State 0) and that the laptop is on the hotspot (DEC-08).

## Next Phase Readiness

- Ready for Plan 01-06 (breadboard wiring, A0 range test, calibration, true USB power cycles, phone browser). The board is flashed and deployed; `firmware/device_config.json` has `backend_host` set to the laptop's hotspot IP (`10.243.121.49`), which changes if the hotspot hands out another address (`device.py set-host`).
- Not proven here: true USB power-cycle boots and the phone reaching the dashboard (Plan 01-06). `mpremote reset` is only a stand-in.
- `.claude/CLAUDE.md` still describes an ESP32 (follow-up for the user).

## Self-Check: PASSED

Files found: firmware/pins.py, tests/test_pins.py, docs/evidence/{chip-id,flash,hotspot,board-runs,01-05-pytest}.txt, docs/pruebas/01-05.md, docs/decisiones.md (DEC-08). Commits found: f0e3df7, 7e5bf6e, 5800832, e25ea98. `uv run pytest -q -rs`: 404 passed, none skipped. `tools/device.py token --check` prints `token ok`; `db device ok`; `firmware/bin/` and `firmware/device_config.json` are untracked.

---
*Phase: 01-print-started-and-hotspot-proven*
*Completed: 2026-12-08*
