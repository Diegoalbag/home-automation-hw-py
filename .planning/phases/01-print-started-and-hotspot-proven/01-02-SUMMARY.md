---
phase: 01-print-started-and-hotspot-proven
plan: 02
subsystem: firmware
tags: [micropython, asyncio, esp32, mpremote, rule-engine, wifi, pytest]
status: complete

requires:
  - phase: 01-01
    provides: "shared/engine.py, firmware/httpmini.py, shared/sala_config.json, backend /ping and /api/device/sync, backend_server fixture"
provides:
  - "firmware/app.py: control_loop (never awaits the network) + net_task (ping at boot, then sync) + run()"
  - "firmware/net.py: connect_known, known networks in list order, no scan (D-13)"
  - "firmware/drivers.py: adc / digital / hcsr04 drivers and make() registry; pins only from the config document, null pin raises (D-07)"
  - "firmware/main.py: 1.5 s safe window, except Exception, machine.reset after a fatal error"
  - "firmware/device_config.example.json and .env.example with CHANGE-ME values only"
  - "tools/device.py: deploy, set-host, ip, watch, engine-cases around mpremote, with --dry-run; mpremote_base() helper for Plan 01-05"
affects: [01-03, 01-04, 01-05]

actuals:
  tokens: 9600
  tasks: 2
  commits: 2
plan_head_before: 120a15b825a40c4197722c09e2413833ec39d7d2

tech-stack:
  added: []
  patterns:
    - "Firmware imports machine and drivers only inside build(), so the laptop harness runs the real app.py with a fake network module and fake sensors"
    - "Structural AST tests guard the safety properties (no network await in control_loop, no scan call, no GPIO literal)"
    - "Tool subcommands print a single `mpremote:` line under --dry-run so the call shape is testable without a board"

key-files:
  created:
    - firmware/net.py
    - firmware/drivers.py
    - firmware/app.py
    - firmware/main.py
    - firmware/device_config.example.json
    - .env.example
    - tools/device.py
    - tests/test_firmware_loop.py
    - tests/test_device_tool.py
    - docs/evidence/01-02-pytest.txt
    - docs/pruebas/01-02.md
  modified: []

key-decisions:
  - "Boot event rides in every report until the first accepted sync (net_ok == 0), so a failed first POST does not lose it"
  - "main.py catches only Exception (narrows the CLAUDE.md catch-everything rule on purpose); Plan 01-03 records it as DEC-06"
  - "deploy chains a second `fs cp` for device_config.json inside the same mpremote call, because one cp cannot rename a file while copying nine others"

patterns-established:
  - "Pin keys in the config document are the only source of GPIO numbers; no firmware file contains one"
  - "Every light transition prints `light <room> <0|1> <reason> <values>` so serial captures show which sensor caused it"

requirements-completed: []
requirements-progress:
  DEV-01: "Firmware side done on the laptop: the shared engine drives the light from a loop that never waits on the network. On-device run is Plan 01-04, breadboard behavior Plan 01-05"
  MAQ-04: "Laptop side done: known-network join in order, one-call set-host and deploy, no secret tracked. Hotspot cold-boot proof is Plan 01-04"

duration: "about 5 minutes"
completed: 2026-11-14
---

# Phase 01 Plan 02: Firmware loop, boot guard and device tool Summary

**The real firmware `app.py` (shared engine + httpmini + net) runs on the laptop with fake hardware: the light stays driven by the engine while a black-hole backend fails, the same task reports to the real uvicorn backend, and a mpremote wrapper deploys it and changes the backend host in one call each, with no GPIO number and no secret in git. 14 new pytest cases pass (35 in the whole suite).**

## Accomplishments

- Task 1 (tracer): `control_loop` polls due sensors through filters, runs `engine.evaluate`, writes the pin and prints `light ...` on every transition; it contains no network call and awaits only `sleep_ms`. `net_task` joins known networks in list order, pings until 200, then POSTs `/api/device/sync` with `X-Device-Token`, and retries the whole body on any `Exception`. Black-hole run: at least 15 ticks, max gap under 300 ms, light on with `auto:trigger`, `net_ok = 0`, `net_fail >= 1`. Real-backend run: `net_ok >= 1`.
- Structural guards (AST): `control_loop` references neither `httpmini` nor `net`; no firmware file calls `scan`; no `Pin`/`ADC` call takes an integer literal; `drivers.make` and `app.build` raise Spanish "pin sin asignar" errors for null pins (D-07). `firmware/pins.py` does not exist.
- Task 2: `main.py` boot guard (1.5 s window, `except Exception`, reset after 5 s, no watchdog); `tools/device.py` with `deploy`, `set-host`, `ip`, `watch`, `engine-cases` and `--dry-run`; `set-host 999.1.1.1` exits 2 with "IP inválida" before anything else; examples hold only `CHANGE-ME`; `firmware/device_config.json` and the env file are git-ignored and untracked (checked by a test).
- Evidence: `docs/evidence/01-02-pytest.txt` (14 passed) and `docs/pruebas/01-02.md` rows F1-02-1 to F1-02-7.

## Task Commits

| Task | Name | Commit |
|------|------|--------|
| 1 (tracer) | Firmware control loop + network task on fake hardware | 69ec77b |
| 2 | Boot guard, env example, device tool, evidence | 5014b4a |

## Deviations from Plan

None - plan executed as written. Small interpretations:

- `control_loop` gained an optional trailing `version=0` keyword, used only for the `v=` field of the status line; the documented signature still works unchanged.
- The null-pin checks for `drivers.make` and `app.build` live inside `test_no_scan_call_and_no_gpio_literals` (with a fake `machine` module) so the suite keeps the planned count of 7 tests.
- Acceptance checks that name the env file (`git check-ignore -q` on it) were not run from the shell because of the secret-read hook rule; the same checks run inside `test_examples_hold_no_secrets` and pass.

## Pending items for later plans

- `docs/decisiones.md` DEC-06 (main.py catches only `Exception`) is written by Plan 01-03, not here.
- `tools/device.py deploy` refuses to run outside `--dry-run` until `firmware/pins.py` exists (Plan 01-04, after `esptool chip-id`). The `fs cp ... : + fs cp cfg :device_config.json + reset` call shape follows the mpremote docs and source (`+` terminator) but has not touched a board.
- Unmeasured on hardware (settled in Plan 01-04): MicroPython behavior of `asyncio.gather`, `wait_for`, stream close, `ticks_ms` accumulation, `sys.path` containing `''`, single-precision floats, and the sensor drivers themselves.
- Maqueta photos remain deferred by the user to the end of the phase.

## Threat Flags

None. `set-host` input is validated with `ipaddress.IPv4Address` and embedded via `repr` (T-02-02); no new network surface beyond the plan's threat model.

## Known Stubs

None. Fake sensors exist only inside tests.

## Self-Check: PASSED

- Files verified present: firmware/net.py, firmware/drivers.py, firmware/app.py, firmware/main.py, firmware/device_config.example.json, .env.example, tools/device.py, tests/test_firmware_loop.py, tests/test_device_tool.py, docs/evidence/01-02-pytest.txt, docs/pruebas/01-02.md.
- Commits verified: 69ec77b, 5014b4a (2 commits measured from plan_head_before).
- `uv run pytest -q`: 35 passed (14 from this plan). `test ! -e firmware/pins.py` holds. `main ok` printed by the main.py guard check.
