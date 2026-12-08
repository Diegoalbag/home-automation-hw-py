# Roadmap: Casa Domótica — Proyecto Integrador

## Overview

Four vertical slices, each demoable when it closes. Phase 1 takes on the two risks that can't be recovered later. It starts the 3D print and proves that the real ESP32 reaches the laptop over the real phone hotspot. It also fixes the sync contract, the database schema and the shared rule engine, so on the breadboard a sensor already switches an LED. Phase 2 delivers the Core Value. A logged-in user watches live readings and switches rooms between Auto and Manual, and both the ESP32 and the simulator follow. Phase 3 adds the data side of the grade: stored history, alerts, sensor parametrización, charts, the printable report and the design artifacts. Phase 4 assembles and calibrates the maqueta and finishes the defense package. Documentation and evidence grow in every phase, not only at the end.

**Schedule assumption:** about 4 working days remain from 2026-11-12. The exact delivery date is unknown and has to be confirmed with the user. Plan on roughly one phase per working day. Phases 1 and 2 are the Core Value path and come first.

**Roles:** Claude writes the code, the OpenSCAD model and the documentation. The user prints, wires, assembles, photographs, tests on the real phone and presents. Steps only the user can do are marked **[HUMAN]**.

**Open inputs:** the exact sensor list, the ESP32 variant and the printer model. Every phase stays sensor-agnostic: drivers, pins, rooms and rules are data in a seed file and `pins.py`, not code. Each phase notes where it needs the sensor list.

**Evidence rule (all phases):** a phase is not closed until its rows in the test table (`docs/pruebas`) have steps, expected result, actual result, an evidence file (screenshot, log, photo or export) and pass/fail. Phase 4 completes the table. It does not start it.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Print Started and Hotspot Proven** - The maqueta is already printed (single room, D-01), the ESP32 reaches the laptop over the real hotspot, and a sensor switches a breadboard LED through the shared engine
- [ ] **Phase 2: Core Loop: The App Controls the House** - Login, a live Spanish dashboard and Auto/Manual control that the ESP32 and the simulator both obey, including when offline
- [ ] **Phase 3: Alerts, History and Reports** - Stored readings and events, alerts with acknowledgement, sensor and global settings, charts, the printable report and the design artifacts
- [ ] **Phase 4: Maqueta Assembled and Defense Ready** - Assembled and calibrated maqueta, finished documentation and test evidence, slides, demo script, rehearsals and code freeze

## Phase Details

### Phase 1: Print Started and Hotspot Proven

**Goal**: The two unrecoverable risks are retired on Day 1. The maqueta is already printed by the user (a single living room, Sala; D-01), the ESP32 reaches the laptop over the real phone hotspot from a cold boot, and on the breadboard a sensor switches an LED through the same rule engine the backend and simulator will use.
**Mode:** mvp
**Depends on**: Nothing (first phase)
**Requirements**: MAQ-01, MAQ-02, MAQ-04, DEV-01, DATA-03
**Success Criteria** (what must be TRUE):

  1. The maqueta is already printed by the user: one open-front living room (Sala) with a pitched roof and furniture (D-01). MAQ-01 and MAQ-02 are satisfied by that print and recorded in `docs/decisiones.md`. **[HUMAN]** Photos of it are in `docs/evidence/maqueta/`.
  2. The pinned Python 3.14 project, the FastAPI backend on `0.0.0.0:8000` and the firmware's HTTP/1.0 client are proven end-to-end by pytest, and the ESP32 runs MicroPython 1.29.0 with the shared engine cases passing on the device.
  3. **[HUMAN]** The ESP32 cold-boots three times in a row, joins the real phone hotspot, and gets a response from the laptop's `/ping` on port 8000 through the macOS firewall. The phone's browser also reaches the laptop. While `/ping` is unreachable, a firmware spike shows that the control loop keeps running, using asyncio streams with a hard timeout.
  4. On the breadboard, changing a sensor (covering the LDR, or triggering the digital input) switches the LED through the shared engine. Holding the value at the threshold does not make it flicker, thanks to hysteresis and the minimum on/off time. The same engine file passes its pytest suite on the laptop.
  5. The sync contract (`POST /api/device/sync`, JSON shapes, config document) is written down. The database built from the models has users, devices, rooms, sensors, rules, settings, readings, events and alerts, and it is exported as `schema.sql`.

**Plans**: 5/6 plans executed
**Plan count rationale**: coarse granularity aims for 1-3 plans per phase. Phase 1 has 6 because of its hardware gates and the board change. Each gate needs its own blocking pause and its own wave: the user's laptop gate (package approval, PostgreSQL server setup, maqueta photos), `esptool chip-id` before any pin exists (D-07), the erase decision with the bench and hotspot session, and the physical breadboard session. On 2026-11-15 the board turned out to be an ESP8266 (DEC-07), not an ESP32: the laptop-side port (01-04) became its own plan because it did not fit inside the two board plans. Laptop-only work (01-01 to 01-04) is kept apart from board work (01-05, 01-06), so a hardware delay never blocks the software foundation.
**Evidence captured**: photos of the printed maqueta (user), `esptool chip-id` output, cold-boot ping log, outage logs, flicker/gesture clip, pytest output, `schema.sql`, `docs/contract.md`, the Phase 1 test-table rows (`docs/pruebas/01-0*.md`) and decision-log entries in `docs/decisiones.md`. The chip variant is recorded in `docs/evidence/chip-id.txt` and the `pins.py` header.
**Sensor list**: known (D-03): LDR, PIR HC-SR501 and HC-SR04 ultrasonic, with one light channel (D-06).
**Gates**: (a) If the ESP32 can't reach the laptop on the real phone by the end of Day 1, switch to the second hotspot or a travel router before any feature work. (b) Retired by D-01: the maqueta is already printed.

Plans:
**Wave 1**

- [x] 01-01-PLAN.md — Blocking user gate first (PyPI pins approval, local PostgreSQL 18 server + `.env` URLs, maqueta photos), then the walking skeleton on the laptop: pinned Python 3.14 project, psycopg reaching the local PostgreSQL, FastAPI `/ping` + `POST /api/device/sync` on `0.0.0.0:8000`, firmware HTTP/1.0 helper (`httpmini.py`) proven over real sockets, shared engine (require/trigger/hold, hysteresis, dwell, manual, default) + `sala_config.json` with pytest (wave 1)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 01-02-PLAN.md — Firmware harness on the laptop, no board and no GPIO numbers: drivers, known-network join, control loop + network task proven with fake hardware against the real backend, boot guard, `tools/device.py` (deploy, set-host, ip, watch, engine-cases) proven with `--dry-run` (wave 2)
- [x] 01-03-PLAN.md — Generic SQLAlchemy schema on the local PostgreSQL server (user decision 2026-11-14), seeded from the config document and tested against `casa_test`, + `docs/schema.sql` via `pg_dump`, sync contract `docs/contract.md` checked against the code, and D-01 records (MAQ-01/MAQ-02 satisfied by the user's printed maqueta, photos checked) plus DEC-05 PostgreSQL and DEC-06 boot guard (wave 2)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 01-04-PLAN.md — ESP8266 port on the laptop, no board write (replan 2026-11-15): blocking compiler-route decision first ("no compile toolchain": official v1.29.0 tag build, vetted PyPI wheel, or `.py` sources), `ADC(0)` driver on a faithful fake, deploy in the chosen format that removes shadowing files, access point off + host name, `memgc` after `gc.collect()` per sync, 160 MHz, `device.py token`, device id `casa-sala`, contract without `atten`, DEC-07 board and compiler decision (wave 3, one blocking decision, no board)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 01-05-PLAN.md — ESP8266 bring-up and hotspot proof: blocking erase decision with the bench/secrets/firewall setup, `esptool chip-id` first, then `pins.py` and config pins from its result and the board labels (D-07), backup + erase + MicroPython 1.29.0 flash, token + `casa` database reseeded as `casa-sala`, deploy in the DEC-07 format, engine cases and 5-minute memory gate on the board, cold resets to `/ping` over the real hotspot with the firewall reachability record, refused and black-holed backend, DEC-08 (wave 4)

**Wave 5** *(blocked on Wave 4 completion)*

- [ ] 01-06-PLAN.md — Breadboard calibrated and demonstrated: `tools/calibrate.py` with the A0 range test before the LDR (tracer), gated wiring + calibration + physical session (three USB power cycles, phone browser, hand gesture, threshold hold, PIR, no-backend power cycle, maqueta photos), every capture checked automatically, row F1-03-8 settled (wave 5)

### Phase 2: Core Loop: The App Controls the House

**Goal**: The Core Value works end to end. A logged-in user sees each room's readings and light state live, switches rooms between Auto and Manual, turns lights on and off, and edits Auto rules. The ESP32 on the breadboard and the simulator both obey. The ESP32 keeps the lights working when the laptop or the hotspot goes away.
**Mode:** mvp
**Depends on**: Phase 1 (contract, schema, shared engine, proven hotspot path)
**Requirements**: AUTH-01, AUTH-02, AUTH-03, AUTH-04, CTRL-01, CTRL-02, CTRL-03, DEV-02, DEV-03, DEV-04, DEV-05, LIVE-01, LIVE-02, LIVE-03, QUAL-01, QUAL-02
**Success Criteria** (what must be TRUE):

  1. A user can register, log in, stay logged in across page reloads, and log out from any page. Opening the dashboard while logged out redirects to the login page, and the users table holds only password hashes.
  2. With only the simulator running (no hardware), the Spanish dashboard updates each room's readings and light state without a reload. It shows an online badge with "última señal hace N s" and a reason for each light's state, such as "Auto: luminosidad 120 < umbral 300" or "Manual desde la app". When the simulator stops, the badge changes to "sin señal" within about 5 s.
  3. **[HUMAN]** The user switches a room to Manual and turns its light on and off from the app, and the breadboard LED follows within about 2 s. Back in Auto, the user edits the rule's threshold, and the ESP32 starts switching at the new value. It reports readings and light state about once per second.
  4. **[HUMAN]** With the laptop server stopped or the hotspot off, the breadboard LED still reacts to the sensor, including after the ESP32 is power-cycled. When the server or hotspot comes back, the ESP32 reconnects without a reflash and the badge turns online again. The backend address on the ESP32 can be changed with one `mpremote` command.
  5. **[HUMAN]** With the laptop offline from the internet, the dashboard loads fully styled from local assets, in Spanish. It is readable on the projector at 1280x720 and on the user's phone over the hotspot.

**Plans**: 1/3 plans executed
**Evidence captured**: login and dashboard screenshots (projector size and phone), a Manual-toggle clip, the offline and reboot test log, a reconnect log, the offline-asset check, and test-table rows for AUTH, CTRL-01 to CTRL-03, DEV and LIVE-01 to LIVE-03.
**Needs the sensor list for**: the real seed file (rooms, sensors, pins, default rules). Until it arrives, the simulator and seed use a placeholder set of rooms with `digital` and `adc` sensors.
**Parallel tracks**: the three plans can run side by side once Phase 1 closes. The firmware track needs the breadboard. The other two don't.
**UI hint**: yes

Plans:

**Wave 1**

- [x] 02-01-PLAN.md — Blocking package approval first (six PyPI pins + three vendored browser files for the whole phase; the user chose "Approve all" during planning on 2026-12-02 and confirms at the checkpoint, reply recorded verbatim), then the tracer: `tools/simulator.py` → database-backed `POST /api/device/sync` (token checked against `devices.token_hash`) → reported state in PostgreSQL → a Manual switch bumps `config_version` → the simulator follows within 2.5 s; then register/login/logout with pwdlib Argon2id and a signed session cookie, protected house page and `/api/state`, Spanish pages (wave 1, one blocking approval)

**Wave 2** *(blocked on Wave 1 completion)*

- [ ] 02-02-PLAN.md — Live Spanish dashboard: SSE stream (snapshot, then deltas) proven against the simulator process, Auto/Manual and manual switch with HTMX swaps and no-JS fallback, Spanish reason text from the reported code, rule editor with Spanish validation, vendored Pico/HTMX/Chart.js checked against npm integrity, projector and phone styling, offline-asset tests, then the [HUMAN] offline/projector/phone screenshots (wave 2)

**Wave 3** *(blocked on Wave 2 completion; its bench checkpoint also needs Plans 01-05 and 01-06)*

- [ ] 02-03-PLAN.md — Firmware obeys the app and survives without it: `firmware/cfgstore.py` merges only behaviour keys (never pins) and saves atomically on version change, server change → firmware pin within 2.5 s on the laptop harness, offline boot from flash, Wi-Fi rejoin through the known-network list, backend return without restart, contract section 8, then the [HUMAN] breadboard session (needs Plans 01-05, 01-06 and 02-02) (wave 3)

### Phase 3: Alerts, History and Reports

**Goal**: The app becomes a record of what the house did. Readings and events are stored, alerts open, resolve and get acknowledged, the user tunes sensors and global parameters, and history, charts and a printable report present it all. The design artifacts for the documentation are generated from the real code.
**Mode:** mvp
**Depends on**: Phase 2 (backend sync, dashboard shell, simulator). It needs the backend only, so it can start while Phase 2's firmware track is still in hardware testing.
**Requirements**: DATA-01, DATA-02, LIVE-04, ALRT-01, ALRT-02, ALRT-03, ALRT-04, CTRL-04, CTRL-05, QUAL-03, RPT-01, RPT-02, RPT-03, RPT-04, DOC-02
**Success Criteria** (what must be TRUE):

  1. The dashboard's event timeline lists light, mode, configuration, connection and login changes with server timestamps. Readings are stored downsampled (when a value moves past its deadband or about every 10 s), not once a second.
  2. Stopping the simulator or the ESP32 for 15 s opens exactly one "dispositivo desconectado" alert, which resolves itself when the device returns. A reading outside a sensor's valid min/max opens an out-of-range alert. An enabled sensor that goes silent while the device is online opens a sensor-stale alert. The user can filter the alert list by status and acknowledge alerts, and there is never more than one open alert per type and source.
  3. The user can edit each sensor's name, room, unit, enabled flag and valid min/max with its live value shown beside the inputs, and can edit the global sync interval and offline timeout. Invalid input (min above max, an empty name, an out-of-range interval) is rejected with a clear Spanish message on every form.
  4. The user can browse reading and event history filtered by room, sensor and date, with pagination. Each sensor has a chart over time. A printable summary report (min/avg/max per sensor, hours each light was on, alert counts) saves as a PDF with the browser's "Guardar como PDF". Seeded demo history fills the charts and is labelled "simulado".
  5. The design artifacts exist in `docs/`: OpenSCAD renders of the maqueta design, the component list, the connection diagram with a pin table generated from `pins.py`, screenshots of the main screens, an ER diagram generated from the models, and the system flow diagram.

**Plans**: 2/3 plans executed
**Evidence captured**: alert lifecycle screenshots, an exported report PDF, chart and history screenshots, a validation-error screenshot, the generated diagrams, and test-table rows for data registration, database connection, reports and alerts.
**Needs the sensor list for**: realistic valid min/max values and units, and the final pin table and component list. If the list is still missing, the diagrams are regenerated in Phase 4.
**UI hint**: yes

Plans:

**Wave 1**

- [x] 03-01-PLAN.md — Storage and alerts. Tracer first: simulator silence → watchdog in the server → exactly one "Dispositivo desconectado" alert on /alertas, resolved when the simulator returns. Then readings stored by deadband or a 10 s heartbeat, events for light, mode, configuration, connection and login changes, the live "Actividad reciente" timeline, out-of-range and sensor-stale alerts, acknowledge and status filter, dedupe and the watchdog/sync race test. A `source` column (board, sim, demo, app) is added in place with `upgrade_schema`, then DEC-10, the contract sentence and the `schema.sql` export (wave 1, no pause)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 03-02-PLAN.md — Parametrización. Tracer first: the /sensores editor next to live values, where a range edit drives the out-of-range alert and a rename reaches the simulator through the version bump. Then /ajustes (sync interval 500..60000 ms, offline timeout 5..600 s, at least two intervals) with a badge that follows the interval, and Spanish validation on every form (novalidate, Spanish handlers for validation and not-found errors, a sweep over every POST route) (wave 2, no pause)

**Wave 3** *(blocked on Wave 2 completion)*

- [ ] 03-03-PLAN.md — History and reports. Tracer first: the demo-history seeder (source demo, labelled "simulado", replaces only its own rows) → /historial with filters and pagination. Then a Chart.js chart per sensor, the printable report (min/avg/max, light hours, alert counts, print CSS), and `tools/design_artifacts.py` generating the ER diagram, pin table, connection diagram and floor-plan sketch into `docs/diseno/` with the component list, flow and index. Ends with the one batched [HUMAN] check for all of Phase 3: alert lifecycle, validation error, screens, report saved as PDF (wave 3, one blocking human check)

### Phase 4: Maqueta Assembled and Defense Ready

**Goal**: The real maqueta runs the whole demo over the real hotspot, calibrated for the room where it will be presented. Every graded deliverable is finished: documentation, test evidence, slides, demo script, backup video, code walkthrough and a tagged code freeze.
**Mode:** mvp
**Depends on**: Phase 1 (printed parts), Phase 2 (firmware and core loop), Phase 3 (stored data, reports and design artifacts for the documentation). Assembly can start as soon as parts come off the printer.
**Requirements**: MAQ-03, MAQ-05, DOC-01, DOC-03, DOC-04, DOC-05, DOC-06
**Success Criteria** (what must be TRUE):

  1. **[HUMAN]** The assembled maqueta lights each room through its transistor channel, with the sensors mounted. In a dark room, no light bleeds between rooms. From a cold boot on the real hotspot, the full demo runs on the maqueta. A 2-3 hour soak finishes with flat free memory and no socket errors before the watchdog is enabled.
  2. **[HUMAN]** In the presentation room, the user reads the live raw values in the app, sets each threshold, and records the calibrated values. The rehearsed demo gestures (covering the LDR, waving at the sensor) switch the lights reliably.
  3. The Spanish documentation draft covers all 16 template sections, from Portada to Bibliografía, using the real project. `[[PENDIENTE]]` placeholders remain only for the user's personal details, photos and conclusions. The test table covers data registration, sensors, database connection, reports, alerts and the maqueta, with evidence for every row, traced to the requirement IDs.
  4. Spanish slides, a timed demo script, a rehearsal checklist, a backup-video plan and a tagged code freeze all exist. **[HUMAN]** The user completes three timed rehearsals, records the backup video and takes a database backup.
  5. A code walkthrough and a Spanish Q&A guide cover every module (firmware, engine, sync API, dashboard, alerts, reports, database, OpenSCAD model), so the user can explain each one at the defense.

**Plans**: 3 plans
**Evidence captured**: maqueta photos (user), soak log, calibration record, the finished test table, the rehearsal checklist with timings, and the backup video (user).
**Needs the sensor list for**: final wiring, mounts, rules and calibration. A sensor that needs a driver beyond `digital`, `adc` or `dht` costs about half a day here.

Plans:

- [ ] 04-01: Assembly support: wiring guide from `pins.py`, light-isolation fixes, cold-boot checklist, soak run, then watchdog, plus a calibration procedure
- [ ] 04-02: Documentation: the 16-section Spanish draft from the real artifacts, the completed test table with traceability, and a placeholder sweep with credentials redacted
- [ ] 04-03: Defense package: slides, demo script, rehearsal checklist, backup-video plan, code walkthrough, Q&A guide, and the code freeze tag

## Cut Order (if behind schedule)

Cut from the top of the list first. The Core Value path (Phases 1 and 2) is never cut.

1. **RPT-04**: shrink the seeder to a minimal script with a few hours of labelled history.
2. **ALRT-03**: drop the sensor-stale alert. Device-offline and out-of-range stay.
3. **CTRL-05**: global parameters stay as seed values, shown read-only.
4. **RPT-02**: one chart for the most visible sensor instead of one per sensor.
5. **RPT-01**: history filters drop to room and date only.
6. **CTRL-04**: the sensor editor keeps enabled and valid min/max only, with the live value beside them.
7. **QUAL-02** (phone part): projector readability stays and phone polish goes.
8. **DOC-06**: the Q&A guide shrinks to the ten most likely questions.

**Never cut:** the device sync, Auto with hysteresis, the offline fallback, manual on/off, login, the live dashboard with the online badge, the device-offline and out-of-range alerts with acknowledgement, the history table, one chart, the printable report, the event timeline (nearly free once events exist), `schema.sql`, the 16-section documentation, the test evidence, the slides and the backup video.

**Maqueta fallback:** if the print isn't viable by the end of Day 2, build a foam-board or cardboard house with the same floor plan and record the decision in the documentation. The software and the demo don't change.

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4. The Phase 1 print runs in the background through Phases 2-3. Phase 3 can overlap Phase 2's firmware hardware testing.

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Print Started and Hotspot Proven | 5/6 | In Progress|  |
| 2. Core Loop: The App Controls the House | 1/3 | In Progress|  |
| 3. Alerts, History and Reports | 2/3 | In Progress|  |
| 4. Maqueta Assembled and Defense Ready | 0/3 | Not started | - |
