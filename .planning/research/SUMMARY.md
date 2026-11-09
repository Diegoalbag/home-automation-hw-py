# Project Research Summary

**Project:** Casa Domótica (Proyecto Integrador, solo build, under one week)
**Domain:** Sensor-driven lighting maqueta. ESP32 + MicroPython firmware, Python/FastAPI web app on the laptop, SQLite, browser dashboard over a phone hotspot.
**Researched:** 2026-11-09
**Confidence:** MEDIUM overall. HIGH on the software architecture and package versions. LOW-MEDIUM on the network and hardware path, which is where the schedule risk is.

## Executive Summary

Casa Domótica is a small edge-controlled IoT system wrapped in a graded university project. Experts build this shape of system as an edge controller that runs its own rules, receives versioned desired-state configuration from a central backend, and talks to it over plain HTTP. The ESP32 owns sensor reading and Auto-mode rule evaluation, and it keeps its last configuration in flash, so the lights still react when the backend or the hotspot drops. The backend owns users, configuration, history, alerts and the dashboard. It never decides whether a light is on in Auto mode. It only decides what the rules are.

The recommended approach is one Python process (FastAPI + Jinja2 + HTMX + Server-Sent Events) with SQLite behind SQLAlchemy. The ESP32 calls one endpoint, `POST /api/device/sync`, about once per second. Manual mode is desired state in the configuration, not a command queue. A pure-Python rule engine (`shared/engine.py`) runs unchanged on the ESP32, in a simulator, and in pytest. Every front-end asset is vendored locally, because the defense has no internet. The sensor list is still unknown, so drivers, pins, rules and sensor metadata are data (a seed file and database rows), not code.

The key risks are physical and network, not software. The 3D print is the critical path and must start by the end of Day 1, after a coupon test. The laptop-to-ESP32 path over the real phone hotspot (2.4 GHz only, possible client isolation, macOS firewall, a laptop IP that changes) can fail in ways desk research cannot settle, so it is tested on Day 0-1 and not on defense day. The main software risk is MicroPython network I/O blocking the control loop, which would freeze the lights when the backend is slow. The design avoids this by running network I/O in its own asyncio task with hard timeouts, so the control loop never waits on it.

## Key Findings

### Recommended Stack

Full detail is in STACK.md. Core choices:

**Firmware (ESP32)**
- MicroPython v1.29.0 stable (`ESP32_GENERIC` build). Do not use the v1.30 preview nightlies. Flash offset is 0x1000 for a classic ESP32 and 0x0 for S3/C3.
- esptool 5.6.0 for flashing (`chip-id` first), mpremote 1.29.0 for file copy, REPL and soft reset.
- Built-in drivers cover the likely sensors: `dht`, `machine.ADC`, `machine.Pin`, `machine.time_pulse_us`. Vendor a single file for anything else.

**Backend (Python 3.14.7, managed with uv)**
- FastAPI 0.162.2 with Uvicorn 0.54.0, one worker, bound to `0.0.0.0`. Serves the device API, dashboard pages and the SSE stream. Chosen over NiceGUI 4.0.0 (breaking major release five days old) and Django (heavier than a one-week build needs).
- Jinja2 3.1.6 and HTMX 2.0.11 (vendored). Spanish server-rendered templates, with forms and partial updates and no JS build step.
- sse-starlette 3.7.0 for live updates. SSE is preferred over WebSocket because the browser only needs server-to-browser pushes and the browser reconnects on its own.
- SQLAlchemy 2.1.8 on SQLite (WAL mode, `foreign_keys=ON` per connection). The ORM models are the schema source; export `schema.sql` as the database deliverable. No Alembic: on schema change, delete the file and reseed.
- Browser auth: pwdlib[argon2] 0.3.1 for hashing and Starlette `SessionMiddleware` with a signed cookie. Not passlib (unmaintained), not raw bcrypt, not JWT.
- Device auth: a random shared token in the `X-Device-Token` header, compared with `secrets.compare_digest`.

**Frontend (vendored into `static/`, no CDN)**
- Pico CSS 2.1.1 (responsive, minimal CSS), Chart.js 4.6.1 (live and history charts), HTMX 2.0.11.

**Dev, test and tooling**
- pytest for engine and backend tests. httpx2 2.16.0 for the Starlette TestClient (STACK's install test found the `httpx` deprecation warning under Starlette 1.x).
- A simulator (`simulator/sim.py`) that speaks the device protocol. This replaces hardware for web-app work.

**3D model**
- OpenSCAD snapshot 2026.10.11 (`brew install --cask openscad@snapshot`), using the Manifold backend. The stable 2021.01 build is CGAL-only and slow. The Homebrew `openscad` cask was disabled on 2026-09-01 (Gatekeeper), so the plain install path is dead.
- BOSL2 is optional. Vendor and pin it only if rounded parts are wanted.

**Diagrams**
- Mermaid (`erDiagram`, `flowchart`, `sequenceDiagram`) rendered with mermaid-cli 12.2.0. Wokwi for a wiring diagram only if it has the needed parts. A Markdown pin table generated from `pins.py`.

**Version notes that matter**
- SQLAlchemy 2.1 needs Python 3.11+. Use `.where()` instead of `filter_by()` over joins to avoid `AmbiguousColumnError`.
- Uvicorn must run with a single worker. SSE fan-out is in-process.
- Python 3.14.7 passed the researcher's install test for every package listed above. A pinned 3.13 venv is the fallback (see Conflicts).

### Expected Features

Full detail is in FEATURES.md. Table-stakes items map to the PDF's required items and to PROJECT.md. Feature IDs below match FEATURES.md.

**Must have (table stakes; the defense visibly fails without them)**
- T1: registration and login in Spanish, hashed passwords, session cookie, route protection.
- T2 and T3: per-room Auto/Manual toggle, and manual on/off from the app that changes the physical LED within about 1-2 s.
- T4: Auto rule on the ESP32 (sensor, operator, threshold, action) with hysteresis (D5).
- T5: editable thresholds and global parameters (offline timeout, reading interval, hysteresis), pushed to the device, which acknowledges the new version.
- T6: sensor configuration (name, type, room, unit, enabled, valid min/max). Edit and enable/disable, not add/delete.
- T7: live dashboard of readings and light state per room.
- T8 and T9: readings stored (downsampled) and events stored (light changed, mode changed, config changed, device online/offline, login).
- T10: alerts generated, listed and acknowledged, with lifecycle `active -> acknowledged -> resolved`.
- T11 to T13: history with filters and pagination, Chart.js time-series charts, and a printable summary report (min/avg/max per sensor, hours each light was on, alert counts).
- T14: database holding users, rooms, sensors, configuration, readings, events and alerts.
- T15: ESP32 keeps applying the last-known rules when the backend is unreachable (configuration persisted in flash).
- T16: device uploads readings and state, and downloads configuration.

**Should have (cheap differentiators that make the demo convincing)**
- D1: "Online" badge with "última señal hace N s". The best single live-demo signal.
- D2: event timeline on the dashboard. Nearly free once events exist.
- D3: reason text on each room card ("Auto: luminosidad 120 < umbral 300" or "Manual desde la app").
- D5: hysteresis and minimum dwell in the engine from day one. Not optional, because flicker looks like a bug.
- D7: alert de-duplication and auto-resolve on recovery.
- D4 (config round-trip "aplicado / pendiente"), D6 (navbar alert badge), D8 (CSV export), D9 (seeder for demo history), D10 (calibration offset; the valid range is P1 if the out-of-range alert ships), D11 (responsive layout). These are P2 and are cut first if behind.

**Alert set to build (minimum viable)**
- Device offline (Critical): no sync for 15 s. Auto-resolves on return.
- Sensor stale (Warning): an enabled sensor has no new reading while the device is online.
- Out-of-range reading (Warning): value outside the sensor's valid min/max.
- Invalid reading (Warning): the driver returns `None` (sensor fault). Cheap to add with the driver contract.
- P3 only: "Comando no confirmado" and a critical-threshold alert.

**Defer (v2+, belongs in the "Recomendaciones" section of the documentation)**
- Rule builder, schedules, scenes; email or push notifications; extra actuators (servo, buzzer); roles; OTA updates; AI features; dimming or RGB; multi-house; password recovery.

**Do not build**
- Custom rule builder, roles matrix, cloud notifications, dark mode or language switcher, data-retention jobs, sensor add/delete wizard, WebSocket-everything or an MQTT broker, OTA. PDF report generation is also deferred (see Conflicts).

### Architecture Approach

Full detail is in ARCHITECTURE.md. The central decision is that automation lives on the ESP32 and the backend holds desired configuration plus history and alerts. Configuration flows down and telemetry flows up, over one device-initiated HTTP exchange.

**Major components**
1. **Firmware HAL and driver registry.** Turns `{driver, pin, params}` into a `read() -> float | None` callable and drives LED pins. This is the only extension point for sensors. Generic drivers first: `digital` (PIR, button, reed) and `adc` (LDR on ADC1). Add `dht`, `hcsr04` and I2C only when the real list requires them.
2. **Shared rule engine (`shared/engine.py`).** Pure Python with no `machine` imports. Evaluates each room: Auto with threshold rules, hysteresis and any/all combination, Manual from `manual_on`, or the default state. Used by the firmware, the simulator and pytest, so the tested logic is the logic that runs on the board.
3. **Firmware config store.** Persists the last valid configuration to flash with an atomic write (temporary file, then rename). Writes only when the version changes. Ships a safe default for first boot.
4. **Firmware sync client.** An asyncio task with hard timeouts. Walks the list of known Wi-Fi networks, sends the sync request, and applies a new configuration when one arrives. It never blocks the control loop.
5. **Backend device API.** `POST /api/device/sync`. Checks the device token, ingests readings and light state, and returns the configuration only when the device's version is stale.
6. **Backend config service.** One function, `build_device_config()`, is the only place the device JSON is produced. Bumps `config_version` in the same transaction as any change to rooms, sensors or rules.
7. **Backend web routes.** Auth, room mode and manual toggles, thresholds, sensor settings, alert acknowledgement, history and reports. Routes stay thin and call services.
8. **Live hub.** In-process per-client `asyncio.Queue`s feeding the SSE endpoint. Each new connection gets a full snapshot first, then deltas.
9. **Alert engine and offline watchdog.** Creates, de-duplicates and auto-resolves alerts. Runs inside the ingest path and one periodic task.
10. **SQLite (WAL).** Tables: `users`, `devices`, `rooms`, `sensors`, `rules`, `settings` (configuration and `config_version`), `readings`, `events`, `alerts`. This covers the PDF's required data groups. The DDL is in ARCHITECTURE.md.
11. **Simulator.** A CPython script that speaks the same protocol, uses the shared engine and FakeHAL sensors, and has an outage mode. It lets the whole web app be built and demoed before hardware is ready.

**Key patterns**
- **Desired vs reported state.** The backend stores the desired `config_version` and the device echoes the applied version on the next sync. The UI shows "pendiente" until they match.
- **Control loop independent of connectivity.** Sensor read, engine evaluation and LED output run in one task. Network sync runs in another task with `wait_for`.
- **Absolute, idempotent commands.** Manual state is "room 2 manual = ON, version 17", never a toggle.
- **Snapshot then stream.** SSE sends the full state on connect, then deltas.
- **Alert lifecycle with dedupe.** One open alert per (type, sensor or room), auto-resolved when the condition clears, acknowledged by a user. Acknowledging marks it seen and does not hide an unresolved condition.
- **Server timestamps.** The ESP32 has no RTC. It sends `age_ms` and the backend stamps the time. Device wall-clock time is never stored.
- **Downsampled storage.** The DB stores a reading when it moves past a deadband or about every 10 s. Live values come from `sensors.last_value`. Light and mode changes are always stored as events.
- **Config as data.** Rooms, sensors, pins and rules are rows loaded from a seed file. The UI and the app treat sensors generically, with no `if sensor == "ldr"` anywhere.

**Sync contract (write it first; all three implementers follow it)**
- Request: `POST /api/device/sync`, header `X-Device-Token`. Body: `device_id`, `config_version`, `uptime_ms`, `readings` (each with `sensor_id`, `value`, `age_ms`), `lights` (each with `room_id`, `on`, `reason`), `events`.
- Response: `config_version`, plus the full `config` document only when the device's version differs.
- Configuration document: `version`, `sync_ms`, `sensors[]` (`id`, `driver`, `pin`, `params`, `poll_ms`, `smooth`, `deadband`), `rooms[]` (`id`, `light` pin, `mode`, `manual_on`, `combine`, `default`, `rules[]` with `sensor_id`, `op`, `threshold`, `hyst`, `then`).

### Critical Pitfalls

Full detail is in PITFALLS.md. Phase labels there (P-NET, P-FW and so on) map to the roadmap phases in the next section.

1. **The ESP32 cannot reach the laptop over the phone hotspot.** Likely causes: the hotspot advertises only 5 GHz (the ESP32 is 2.4 GHz only); iPhone "Maximize Compatibility" is off; the SSID has a typographic apostrophe or spaces (the default iPhone name uses U+2019); client isolation; uvicorn bound to `127.0.0.1`; a changed hotspot IP; a dismissed macOS firewall prompt. *Prevention:* a Day 0-1 spike on the exact phone and settings. The ESP32 does `GET /ping` against the laptop at `0.0.0.0:8000` (port 8000, since AirPlay uses 5000). Cold-boot three times. Use an ASCII SSID, WPA2, auto-off disabled, and keep a second hotspot in the known-network list. Allow Python in the macOS firewall and verify from another device, not from the laptop itself.

2. **The 3D print is the critical path with no fallback.** A one-piece house is tens of hours, the printer and its availability are unconfirmed, and OpenSCAD is not installed yet. *Prevention:* confirm the printer, bed size, filament and time slot by Day 0. Print a tolerance coupon first (about 30 min: LED hole, PIR and DHT pockets, snap-fit tabs at three tolerances). Build a modular design: a base with a hollow cable cavity, one module per room, and a roof in 2-4 parts, each part printing in about 6 hours or less. Slice every part and record the estimate. Start the full print by the end of Day 1. No new print starts after Day 4. Decide the fallback by Day 2 (foam-board or cardboard maqueta with the same layout; a makerspace or print service as plan C).

3. **MicroPython network I/O stalls the lights.** A blocking HTTP or socket call freezes the single event loop, so the sensors and LEDs stop responding. Socket leaks, heap fragmentation and watchdog misuse cause failures after minutes or hours. *Prevention:* the control loop and the sync task are separate. Sync uses asyncio streams with `wait_for`. A blocking socket call does not yield to asyncio, so `wait_for` cannot interrupt it. Keep payloads under about 1 KB, close every socket in `finally`, call `gc.collect()` once per cycle, and reconnect with a deadline and backoff. `main.py` catches all exceptions and resets after a short delay. Enable the watchdog only after the offline test passes. Run a 2-3 hour soak before the defense.

4. **Pin map, LED driving and power.** On the classic ESP32, ADC2 pins (0, 2, 4, 12-15, 25-27) fail once Wi-Fi is active, so analog sensors must be on ADC1 (GPIO 32-39). GPIO 34-39 are input-only. GPIO 6-11 are the flash, and 0, 2, 12 and 15 are strapping pins. White and blue LEDs on 3.3 V and a 220 ohm resistor are barely lit. Several LEDs on one GPIO exceed the pin budget. A weak USB cable or power bank causes brownout reboots. *Prevention:* write one `pins.py` before wiring, and use it as the only pin source. Use GPIO 32 or 33 for analog (both are ADC1 and can also drive outputs). Drive each room's LEDs through a transistor or logic-level MOSFET, with per-LED resistors sized from the real LED colour. Use a 5 V 2 A wall adapter and a short data cable for the final run, with decoupling caps near the ESP32 and the sensors. Test with Wi-Fi on.

5. **Thresholds tuned at home and flicker at the venue.** The LDR reads differently under classroom light. The maqueta's own LEDs feed back into the LDR. A PIR has warm-up and hold-time settings that make a scale model look wrong. Without hysteresis, the light flickers at the threshold. *Prevention:* hysteresis and a minimum dwell time in the shared engine from day one. Smooth analog values with a moving average over 8-16 samples. Show the live raw value beside each threshold input, so a number can be picked in seconds. Shield the LDR from the room's own LEDs. Calibrate on site 30-45 min early, and rehearse the exact demo gestures (cover the LDR, wave at the PIR).

**Also schedule-critical (not in the top five)**
- **Stale or conflicting state (P12):** show the age of every value ("hace N s"), grey out stale cards, and show "pendiente" until the device echoes the version. Never toggle optimistically.
- **Alert storms and slow charts (P13):** one open alert per episode, a latest-state row for live values, aggregated history for charts.
- **CDN and encoding (P14):** every asset vendored. `<meta charset="utf-8">` and `lang="es"`. Test at 1280x720 and with the laptop offline.
- **Evidence and documentation written last (P15):** the test table starts on Day 1 and is filled as each phase finishes. Evidence cannot be invented later.
- **No script, no backup (P16):** a written demo script, three timed rehearsals, a recorded backup video, a database backup, and a tagged code freeze.

## Where the Research Disagrees

Each conflict is listed with the resolution the roadmap should use.

| # | Topic | What the researchers said | Resolution |
|---|-------|---------------------------|------------|
| 1 | How the ESP32 finds the laptop | STACK: put the laptop IP in the device config, no mDNS, re-check after the hotspot connects. ARCHITECTURE: layered discovery (cached address, UDP broadcast, optional mDNS, manual override, avoid static IP). | Two tiers only. (a) The configured host in `device_config.json`, changed with mpremote in under a minute. This always works and is the baseline. (b) After 3 consecutive sync failures, the ESP32 sends a UDP broadcast DISCOVER on a fixed port, and a ~20-line responder on the laptop answers with its IP and port. The device stores the answer. This is the simplest design that survives a changed laptop IP without a manual step. Drop mDNS (client resolution on MicroPython is undocumented) and drop static IP (it cannot be reserved on a phone hotspot). **Gate:** tier (b) is time-boxed and tested on the real phone on Day 1. If it fails there, ship tier (a) only and make the mpremote update part of the boot checklist. Both tiers need the real-hotspot test. |
| 2 | Manual on/off delivery | STACK: a separate `cmds` list with `ack_cmds`. ARCHITECTURE and PITFALLS: manual state is desired configuration, with no command channel. | Desired state only. A manual change updates the room's `manual_on` and bumps `config_version`. No queue, no acks. The cost is up to one sync interval (about 1 s) of latency, which is acceptable. |
| 3 | Report format | STACK: a PDF report with fpdf2 and matplotlib. FEATURES: no PDF generation; a printable HTML report plus CSV. | Printable HTML report (`@media print`) and CSV export. The browser's "Guardar como PDF" gives a PDF. Skip fpdf2 and matplotlib: fpdf2's core fonts are Latin-1 only, and PDF layout adds time for little grading value. If the requirements later demand a PDF file, add fpdf2 with a bundled DejaVu TTF as a P3 task. |
| 4 | Device API names | STACK: `POST /api/device/sync` with `X-Device-Key` and `cfg_ver`. ARCHITECTURE: `X-Device-Token` and `config_version`, with `age_ms`. PITFALLS: `POST /api/device/readings` and `GET /api/device/sync?v=`. | One endpoint, `POST /api/device/sync`. Header `X-Device-Token`. Field names from ARCHITECTURE.md. The contract is written first and is the reference for all three implementers. |
| 5 | Firmware network client | STACK: the micropython-lib `aiohttp` client with `wait_for(..., 3)`, noting it has no timeout parameter and speaks HTTP/1.0. PITFALLS: `settimeout(2-3)` on blocking sockets, or a raw-socket helper. ARCHITECTURE: asyncio non-blocking streams with `wait_for`. | Asyncio streams only. Either the `aiohttp` client (which uses them) or a ~30-line HTTP/1.0 POST helper built on `asyncio.open_connection`. Blocking socket calls must not run in the control loop, even with a timeout set, because they stall every task for the full timeout. Confirmed or rejected in the first firmware spike (MEDIUM confidence). |
| 6 | Device offline threshold | FEATURES: alert after 15-30 s. ARCHITECTURE: no sync for more than 3 sync intervals (about 3 s). PITFALLS: about 3 missed beats. | Two thresholds on `devices.last_seen_at`. The UI badge shows "sin señal" after about 5 s, for quick feedback. The `device_offline` alert fires after 15 s, so a single Wi-Fi hiccup does not raise an alarm. |
| 7 | Database layer | STACK: SQLAlchemy 2.1 ORM with `create_all`. ARCHITECTURE: raw SQLite DDL, no ORM. | SQLAlchemy 2.1 declarative models are the source, and `schema.sql` is generated from them for the deliverable. The ARCHITECTURE DDL is the target schema either way, including the partial unique index on open alerts (SQLAlchemy supports it through `sqlite_where`). If the ORM setup costs more than half a day, raw `sqlite3` with that DDL is an acceptable fallback. The schema is unchanged either way. |
| 8 | LED driving | STACK: one resistor per LED on its own GPIO. PITFALLS: a transistor or MOSFET per room by default, direct GPIO only for a single red or green LED. ARCHITECTURE: transistors beyond a few LEDs. | One transistor or logic-level MOSFET per room light channel (BC337 or 2N2222 with a base resistor, or IRLZ44N or 2N7000), with per-LED resistors sized for the real LED colour and the LED supply on 5 V. Only a single red or green LED per room may go straight to a GPIO. |
| 9 | Python version | STACK: Python 3.14.7 passed the install test for all packages. PITFALLS: 3.14 is new, so consider a pinned 3.12 or 3.13 venv if wheels are missing. | Use 3.14.7. Make the fallback decision (a pinned 3.13 venv) within the first hour of Day 1, not later. |

## Implications for Roadmap

The phase structure below is the recommended starting point for the roadmapper. Day numbers are an indicative planning assumption, derived from the day plan in PITFALLS.md and the build order in ARCHITECTURE.md. They total about six working days, with one day of slack before the defense.

### Phase 1: Print start and hotspot spike (Day 0-1)

**Rationale:** The two failures that cannot be recovered within the week are the print and the network path. The print is a passive wait, so starting it early costs nothing. The network needs the real phone and can fail for reasons no desk research shows.

**Delivers:**
- Printer, bed size, filament and time slot confirmed. Chip variant confirmed with `esptool chip-id`. OpenSCAD snapshot installed and a test model rendered with Manifold.
- A parametric, modular house: base with cable cavity, one module per room, roof in 2-4 parts, generic sensor and LED mounts. Tolerance coupon printed first. Full print started by the end of Day 1.
- A minimal FastAPI `/ping` route on `0.0.0.0:8000`. The ESP32 joins the phone hotspot from cold boot three times and reaches the laptop. The phone browser loads the dashboard URL. The macOS firewall allows Python.
- `pins.py` written as the single pin source, plus a wiring plan generated from it.
- A time-boxed (2 hours maximum) UDP broadcast test for conflict 1.

**Addresses:** the preconditions for T15 and T16, and the maqueta deliverable.

**Avoids:** Pitfalls 1, 2 and 3 (hotspot, reachability, firewall), 4 (pin map), 9 and 11 (print time and fit).

**Uses:** OpenSCAD snapshot, esptool 5.6.0, mpremote 1.29.0, uvicorn.

**Gate:** if the ESP32 cannot reach the laptop on the real phone by the end of Day 1, switch to the second hotspot or a travel router before any more feature work.

**Research flag:** yes, as a hands-on spike rather than library research (see Research Flags).

### Phase 2: Contract and backend core (Day 1-2)

**Rationale:** The protocol, configuration document, schema and shared engine are the only serial dependency. The backend, simulator and firmware all depend on them, so they come first.

**Delivers:**
- Protocol specification with JSON shapes (written first).
- SQLAlchemy models for users, devices, rooms, sensors, rules, settings, readings, events and alerts. Seed script for rooms, sensors and a demo user.
- Register and login with pwdlib and a session cookie, in Spanish.
- `POST /api/device/sync` with the device token and config versioning. `build_device_config()` as the single producer of the device JSON.
- `shared/engine.py` with pytest coverage for threshold, hysteresis, any/all, manual, stale sensor and default state.

**Addresses:** T1, T2 (data model), T5, T6, T8, T9, T14. Sets up T4 and T15.

**Avoids:** Pitfall 12 (desired vs reported state, versioned sync), Pitfall 13 (readings split from latest state, WAL, indexes), Pitfall 15 (the test table starts here).

**Uses:** FastAPI 0.162.2, SQLAlchemy 2.1.8, pwdlib 0.3.1, Starlette `SessionMiddleware`.

**Research flag:** none. Standard patterns.

### Phase 3: Device side, simulator and firmware (Day 2-4, two tracks in parallel)

**Rationale:** The simulator unblocks the web app without hardware. The firmware is then tested against the same contract. Firmware network I/O is the highest-risk code, so its spike comes before the sync client.

**Delivers:**
- **Simulator track:** CPython script that speaks the sync protocol, uses the shared engine, has scripted and manually set fake sensors, and an outage mode.
- **Firmware track, spike first:** asyncio-stream HTTP POST with a hard timeout against the Phase 1 `/ping` route. Confirm the control loop keeps running while the server is down.
- Firmware: boot order is load flash config, start the control loop, then Wi-Fi, then sync. Drivers `digital` and `adc`, plus `dht` only if the sensor list includes one. Atomic config writes. A gitignored `device_config.json` (with an example file) listing the Wi-Fi networks, the device token and the configured host.
- Offline test: kill the server and the lights still respond. Restart the server and the device reconciles.

**Addresses:** T3, T4, T5 (device side), T15, T16, D5 (hysteresis).

**Avoids:** Pitfall 4 (pins), 5 (LED driving), 6 (power and decoupling), 7 (hysteresis and smoothing), 8 (blocking calls, memory, reconnect).

**Uses:** MicroPython v1.29.0, mpremote 1.29.0, asyncio, esptool 5.6.0.

**Research flag:** yes, a short spike before writing the sync client (MicroPython asyncio stream I/O, the `aiohttp` client's actual timeout and HTTP/1.0 behavior, memory budget, ADC noise on GPIO 32 or 33, Wi-Fi power-save mode).

### Phase 4: Dashboard and control (Day 3-4)

**Rationale:** This is the Core Value on screen: manual control, live state and configuration. It needs the backend core and can run against the simulator.

**Delivers:**
- Spanish login and registration pages.
- Room cards with Auto/Manual mode and a manual on/off switch. The switch is disabled in Auto, with an explanation.
- Threshold and sensor editing, with the live reading shown beside each input.
- Live view over SSE (snapshot, then deltas).
- Online badge (D1), reason text (D3), "pendiente / aplicado" configuration status (D4), event timeline (D2).
- Vendored Pico CSS, HTMX and Chart.js. `charset` UTF-8 and `lang="es"`. Layout tested at 1280x720 and on a phone.

**Addresses:** T1, T2, T3 (UI), T5, T6, T7, D1, D2, D3, D4, D11.

**Avoids:** Pitfall 12 (stale values, optimistic toggles) and 14 (CDN dependency, encoding, projector size).

**Uses:** Jinja2 3.1.6, HTMX 2.0.11, sse-starlette 3.7.0, Pico CSS 2.1.1.

**Research flag:** none. Standard patterns.

### Phase 5: Alerts, history and reports (Day 4-5)

**Rationale:** Needs events and readings flowing, which the simulator already provides. This closes the feature set. Everything after it is integration and evidence.

**Delivers:**
- Alert engine: device offline (15 s), sensor stale, out-of-range, invalid reading. One open alert per (type, sensor or room). Acknowledge, auto-resolve, and a list with status and severity filters.
- History tables with room, sensor and date filters, plus pagination.
- Chart.js line chart per sensor, with light on/off periods where practical.
- Printable report page (min/avg/max, hours each light was on, alert counts) and CSV export.
- A seeder for demo history. Any simulated data is labelled as simulated in the app and in the documentation.

**Addresses:** T8 to T13, T10, D6, D7, D8, D9, D10 (valid range).

**Avoids:** Pitfall 13 (alert storms, slow charts, empty reports) and 14.

**Uses:** sse-starlette, Chart.js 4.6.1, Python's `csv` module.

**Research flag:** none. Standard patterns.

### Phase 6: Real hardware on the hotspot, and soak (Day 4-5, overlaps Phase 5)

**Rationale:** Integration on the real device, the real phone and the real network path. The soak test finds memory and socket leaks that desk tests cannot.

**Delivers:**
- End-to-end run with the real ESP32, sensors and LEDs on the breadboard, on the real hotspot.
- Cold-boot checklist. Kill-server and hotspot-toggle tests. Reconnection confirmed without a reflash.
- The UDP broadcast tier enabled only if the Phase 1 test passed (conflict 1).
- A 2-3 hour soak with `gc.mem_free()` flat and no socket errors. Start the soak no later than mid-Day 5, so it finishes before rehearsal.
- The watchdog is enabled only after the soak passes.
- Power test on the wall adapter.

**Addresses:** T15 and T16 verified on hardware. D1 verified.

**Avoids:** Pitfalls 1, 2, 3 (network path), 6 (power), 8 (soak), 12 (restart behavior).

**Uses:** mpremote, uvicorn, the watchdog timer (after the soak passes).

**Research flag:** none beyond the Phase 1 and Phase 3 spikes. This is a testing phase.

### Phase 7: Maqueta assembly and calibration (Day 4-6; no new prints after Day 4)

**Rationale:** Depends on the printed parts and the final wiring. It is the only phase where the print schedule matters. Calibration needs the room's real light, so it happens late.

**Delivers:**
- Module fit check. Light isolation between rooms (dark filament or black lining, LED hoods with a diffuser). Cable routing and a removable base lid.
- The final sensor list applied to the seed file and `pins.py`. OpenSCAD parameters (`params.json`) adjusted for any late change.
- On-site calibration with thresholds recorded. Demo gestures rehearsed.
- Photos of the assembled maqueta for the evidence pack.

**Addresses:** the maqueta deliverable, and T4 under real conditions.

**Avoids:** Pitfalls 4, 6, 7 (calibration) and 11 (fit, light bleed, cable routing).

**Uses:** OpenSCAD parameters.

**Research flag:** no formal research. Depends on the printer and the final sensor list. If the sensor list needs a driver beyond `digital`, `adc` and `dht`, budget half a day.

### Phase 8: Documentation, evidence, rehearsal and freeze (continuous from Day 1; final Day 5-7)

**Rationale:** The documentation is a graded third of the project and cannot be written in one night. Evidence must be captured as each phase finishes.

**Delivers:**
- Test table from Day 1: REQ, test ID, steps, expected result, actual result, evidence file, pass/fail, date. Traceability table linking each requirement to its test and evidence.
- The 16-section Spanish documentation, drafted section by section from the real artifacts.
- Diagrams generated from the code where possible: Mermaid ER diagram from the models, pin table from `pins.py`, system flow diagram.
- Presentation slides. A Spanish Q&A list. The student can explain every module (see Gaps).
- Three end-to-end timed rehearsals. Recorded backup video. Database backup. Tagged code freeze. Search for placeholders (`[[PENDIENTE]]`) and redact credentials in screenshots.

**Addresses:** the documentation, presentation and evidence deliverables.

**Avoids:** Pitfalls 15 (evidence and documentation) and 16 (no script, no backup).

**Research flag:** none.

### Cut Order If Behind Schedule

- **Never cut:** the device sync; Auto with hysteresis; the offline fallback; manual on/off; login; the live dashboard with the online badge; the device-offline and out-of-range alerts with acknowledgement; the history table; one chart; the printable report; the evidence and documentation.
- **Cut first:** D12 (light strip under the chart); "Comando no confirmado" alert; the critical-threshold alert; D10 (calibration offset); D8 (CSV export, if short); D9 (seeder beyond a minimal version); D6 (navbar badge); D11 (polish); the UDP broadcast tier (already gated); D4 (round-trip status) if the version display is hard.
- **Keep even when tight:** the event timeline (D2), because it is nearly free once events exist.

### Phase Ordering Rationale

- **Print and network first.** These are the only failures that cannot be recovered within the week, and the print runs unattended.
- **Contract before code.** The protocol, schema and engine are the only serial dependency. Backend, simulator and firmware then build in parallel.
- **Simulator before hardware.** The web app is the largest graded surface, and it does not need the print or the breadboard to be built and tested.
- **Shared engine from day one.** One engine used by firmware, simulator and tests means the simulator cannot pass where the board fails, and hysteresis comes with it.
- **Firmware network spike before the sync client.** This is the highest-risk code, and it is the one that stalls the lights if it is wrong.
- **Dashboard before reports.** The live, controllable demo is the Core Value. Reports reuse the same stored data.
- **Hotspot and soak before final assembly.** Assembly is the last risk-bearing step, and it is the only one that depends on the print.
- **Documentation starts on Day 1.** It is updated per phase from real artifacts, so it cannot drift from the built system.

### Research Flags

**Needs hands-on validation during planning (Phase 1 and Phase 3):**
- **Phase 1 (hotspot and print spike):** client isolation on the specific phone; UDP broadcast and `SO_BROADCAST` on MicroPython's socket module; the iPhone "Maximize Compatibility" setting or the Android band setting; macOS firewall behavior with the Python 3.14 binary; OpenSCAD snapshot install and the Manifold flag spelling (confirm with `openscad --help`); printer bed size.
- **Phase 3 (firmware network I/O):** a short spike on MicroPython asyncio stream I/O, the `aiohttp` client's real timeout and HTTP/1.0 behavior, the memory budget with Wi-Fi on, ADC noise on GPIO 32 or 33, and Wi-Fi power-save settings.
- **Phase 7 (maqueta):** depends on the printer and the final sensor list.

**Standard patterns, skip research-phase:**
- **Phase 2:** FastAPI, SQLAlchemy and pwdlib session auth.
- **Phase 4:** Jinja2, HTMX, SSE and Chart.js.
- **Phase 5:** alert de-duplication, CSV export, printable report.
- **Phase 8:** documentation and evidence.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH for versions and install path; MEDIUM for on-device behavior | Versions checked against PyPI, the npm registry and micropython.org. A Python 3.14.7 install test passed for every listed package. Not run on hardware: the `aiohttp` client, the ADC and DHT code, the OpenSCAD render, Wokwi part names. |
| Features | MEDIUM | Table stakes are derived from the PROJECT.md summary. The orchestrator read the course PDF and confirmed it requires a database and states no DBMS, length, defense duration or AI policy. Rubric-level items still need checking against the PDF during requirements. The differentiator and alert judgments are reasoned, not measured. |
| Architecture | HIGH for patterns; LOW-MEDIUM for discovery and hotspot behavior | Edge rules with versioned configuration, polling sync, SSE, the driver registry and the simulator are established patterns. mDNS on MicroPython and hotspot client isolation rest on forum and community sources. |
| Pitfalls | MEDIUM-HIGH | ESP32 pin, ADC, strapping and MicroPython socket facts are HIGH (vendor documentation and long-standing behavior). Hotspot behavior is MEDIUM to LOW. Tolerance values are MEDIUM. The Sequoia firewall report is LOW. |

**Overall confidence: MEDIUM.** The software design is well supported. The schedule risk sits in the physical and network path, which desk research cannot settle. That path must be tested on Day 0-1.

### Gaps to Address

- **Sensor list (unknown; blocks rules, mounts and the pin map).** Ask for it now. Until it arrives, build with the generic drivers (`digital`, `adc`), a sensor-agnostic seed file and generic mounts. If it adds a DHT, HC-SR04 or I2C sensor, budget half a day in assembly.
- **ESP32 variant (unknown).** Run `esptool chip-id` on Day 0. A classic ESP32 is assumed (flash offset 0x1000, analog on ADC1 at GPIO 32-39). If it is an S3 or C3, the flash offset becomes 0x0, the firmware image changes, and the pin map changes. The change is contained in `pins.py`.
- **Printer model, bed size, filament and availability (unknown).** Confirm on Day 0. Decide the fallback by Day 2. Bambu Studio is installed on the Mac, so a Bambu-class printer is likely but not confirmed.
- **Phone model and OS (unknown).** Hotspot behavior is phone-specific. Test on the exact phone that will be used. Keep a second phone or travel router as a known network.
- **Client isolation and UDP broadcast on the hotspot (untested).** The Day 1 spike gates the broadcast discovery tier. If it fails, ship the configured-host tier and the mpremote update step in the boot checklist.
- **MicroPython asyncio network behavior (untested).** Spike before writing the sync client. Confirm the control loop keeps running while the server is unreachable.
- **OpenSCAD snapshot (cask not installed; Manifold flag spelling unverified).** Install and render a test model on Day 0. Check the backend flag with `openscad --help`.
- **LED colours and count (unknown).** White and blue LEDs need about 3 V forward voltage. Test each colour on the breadboard in Phase 3 at the planned supply. If dim, move the LED supply to the 5 V rail.
- **PIR (conditional).** If a PIR is in the sensor list, add the warm-up lockout, a hold-time setting, and an open lens window to the plan.
- **Rubric line items against the course PDF (partly resolved).** Resolved per the orchestrator: no DBMS mandate, no length, duration or AI-policy constraint, and SQLite is accepted. Still to check: the rubric-level requirements. If the rubric requires a PDF file for reports, add fpdf2 with a bundled DejaVu font as a P3 task.
- **The student must be able to explain all code (process, not policy).** The defense is oral. Plan a walkthrough of each module in Phase 8, and keep the generated code small and readable enough to explain.

## Sources

Aggregated from the four research files, PROJECT.md and the orchestrator's reading of the course PDF.

**Primary (HIGH confidence)**
- micropython.org ESP32 download page (v1.29.0, flash offset) and the ESP32 quickref (Wi-Fi, ADC1 and ADC2 conflict, PWM, WebREPL).
- docs.micropython.org mpremote reference.
- Espressif ESP-IDF ADC documentation (ADC2 and Wi-Fi conflict, ADC1 pin list).
- FastAPI security documentation (pwdlib recommendation).
- SQLAlchemy 2.1 migration guide.
- PyPI and npm registry metadata (checked 2026-11-09).
- Homebrew cask information: `openscad` disabled 2026-09-01; `openscad@snapshot` 2026.10.11.
- NiceGUI 4.0.0 release notes (considered and rejected).
- Wokwi supported-hardware page (ESP32, DHT22, HC-SR04, PIR listed).

**Secondary (MEDIUM confidence)**
- Forum and community threads on ESP32 and iPhone hotspot connection, and on the Maximize Compatibility setting.
- MicroPython forum threads on WLAN first connect and reconnect behavior.
- Elegoo HC-SR501 wiki (PIR delay and sensitivity), MySensors and Home Assistant community threads on PIR noise and decoupling.
- Apple Discussions on hotspot compatibility.
- Webhook Relay and similar notes on the macOS AirPlay conflict on port 5000.
- BOSL2 releases page (v2.0.785).

**Tertiary (LOW confidence; needs validation on hardware)**
- MicroPython forum mDNS client-resolution threads (2019-2021, conflicting).
- Apple Discussions thread on macOS Sequoia blocking LAN connections.
- Roku community thread on hotspot client isolation.
- General knowledge of Home Assistant, Tuya Smart Life, Blynk and ThingsBoard feature sets.

---
*Research completed: 2026-11-09*
*Ready for roadmap: yes. The gaps above are flagged for the first two days and gate Phases 1 and 3.*
