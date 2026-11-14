# Walking Skeleton — Casa Domótica (Proyecto Integrador)

**Phase:** 1
**Generated:** 2026-11-14

## Capability Proven End-to-End

The ESP32 on the breadboard boots on the real phone hotspot, runs the shared rule engine to switch the Sala light from its LDR, PIR and HC-SR04, and reports over HTTP/1.0 to the laptop backend (`/ping`, `POST /api/device/sync`). The backend sits next to a generic schema on a local PostgreSQL server, seeded from the same config document the device runs and exported as `docs/schema.sql`. The PostgreSQL server follows the user decision of 2026-11-14: the course requires a database server.

Plans: 01-01 (laptop skeleton: project, backend, device HTTP client, engine), 01-02 (firmware harness and device tool, laptop only), 01-03 (database, contract, D-01 records), 01-04 (chip-id first, pins, flash, device on the real hotspot), 01-05 (calibration and the breadboard session).

## Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Runtime (laptop) | Python 3.14 pinned (`requires-python >=3.14,<3.15`, `.python-version`), managed by uv with `uv.lock` | Every pinned package was verified on 3.14.7; uv otherwise picks 3.15 on this Mac |
| Backend framework | FastAPI 0.162.2 on `uvicorn[standard]` 0.54.0 (the CLAUDE.md pin: httptools + uvloop), single worker, `--host 0.0.0.0 --port 8000` | Typed validation (422 for free), `/docs` as evidence. RESEARCH verified the device's HTTP/1.0 path on h11 only, so `tests/test_httpmini.py` re-proves it on the `[standard]` server. One worker for in-memory SSE in Phase 2. Port 5000 is taken by AirPlay |
| Firmware | MicroPython 1.29.0 stable on the ESP32, deployed with mpremote 1.29.0 and flashed with esptool 5.6.0 | One language across the project; no compile toolchain |
| Device transport | Device-initiated HTTP/1.0 poll through `firmware/httpmini.py` (asyncio streams, `wait_for` hard timeout, `wait_closed` socket close), backend as an IP literal, no mDNS, no MQTT | Testable on the laptop. The control loop never waits on the network. Works through the phone hotspot NAT |
| Sync contract | One endpoint `POST /api/device/sync`, header `X-Device-Token`, desired-state config versioning (`config_version`, whole `config` only when versions differ), `diag` block; spec in `docs/contract.md`, machine-checked by `tests/test_contract.py` | One contract for firmware, simulator and backend (SUMMARY conflict 4) |
| Rule engine | `shared/engine.py`: import-free, clock-injected; all of `require` AND any of `trigger`, held for `hold_s`; hysteresis per condition; `min_on_s`/`min_off_s` dwell; manual/default modes; reason codes. The same file runs on the ESP32, in pytest and in the Phase 2 simulator | The lights work offline, and logic is tested once (D-09, D-10, D-11) |
| Config-as-data | `shared/sala_config.json` is the config document, the firmware's default config, the pytest fixture and the seed source. Its pin keys stay `null` until `esptool chip-id` identifies the chip (D-07, Plan 01-04); then `firmware/pins.py` becomes the pin source, and a test enforces that the two agree | No sensor-specific code. Calibration edits one file (D-08) |
| Data layer | PostgreSQL 18.6 server on the laptop (Homebrew `postgresql@18` service, localhost only) + SQLAlchemy 2.1.8 `create_all` with psycopg 3.3.9 (`postgresql+psycopg://`, URL from `DATABASE_URL` in the git-ignored `.env`). Foreign keys are enforced natively. No Alembic: `seed --reset` drops and re-seeds. Generic tables `users, devices, rooms, sensors, rules, settings, readings, events, alerts`, with the partial unique index `uq_alert_open` (`postgresql_where`). Tests run against the real `casa_test` database | The course PDF requires a database server (MySQL or PostgreSQL), and the user chose PostgreSQL on 2026-11-14. It runs offline on the laptop. The deliverable is `pg_dump --schema-only --no-owner` into `docs/schema.sql` (DEC-05) |
| Auth | Device: random shared token in `X-Device-Token`, `secrets.compare_digest`, fail closed when unset, DB stores `sha256(token)` only. Users: Phase 2 (pwdlib Argon2 + Starlette signed session cookie) | Adequate for a closed hotspot. Secrets live only in git-ignored `.env` and `firmware/device_config.json` (D-13) |
| Network at the defense | Ordered `networks[]` list on the device (phone hotspot first, backup second), `backend_host` changed with one command (`uv run python tools/device.py set-host <ip>`) | Phone not fixed. No dependence on classroom Wi-Fi (D-13) |
| Deployment target | Local laptop. Database: `brew services start postgresql@18`, which launchd also starts at login. Backend: `uv run --env-file .env uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`. Device: `uv run python tools/device.py deploy` | The defense runs offline on the user's laptop and phone hotspot |
| Directory layout | `backend/app/` (main, db, models, seed), `firmware/` (main, app, net, drivers, pins, httpmini), `shared/` (engine, engine_cases, sala_config.json), `tools/` (device.py), `tests/`, `docs/` (contract, schema.sql, decisiones, pruebas/, evidence/) | Per ARCHITECTURE "Recommended Project Structure". Shared code is importable by both the device and the laptop |

## Stack Touched in Phase 1

- [x] Project scaffold: uv project, Python 3.14 pin, pytest config, `.gitignore` for secrets (Plan 01-01)
- [x] Routing: `GET /ping` and `POST /api/device/sync` with validation and token check (Plan 01-01)
- [x] Database: the local PostgreSQL server is set up at the Plan 01-01 gate and reached by psycopg in the 01-01 tracer. Plan 01-03 adds real writes (seed from the config document), real reads (model and round-trip tests against `casa_test`) and the `pg_dump` schema export
- [ ] UI: no browser UI in Phase 1. The interactive path in this phase is physical: sensor gesture -> engine -> LED, plus device -> API. The Spanish dashboard is Phase 2 (LIVE-01..03, CTRL-01..03)
- [x] Deployment: documented local full-stack run (backend command + `tools/device.py deploy`), proven over the real phone hotspot from resets (Plan 01-04) and from true USB power cycles (Plan 01-05)

## Out of Scope (Deferred to Later Slices)

- Login, sessions, password hashing and the dashboard (Phase 2)
- Serving the config document from the database (`build_device_config()`), Auto/Manual from the app, config persistence in device flash, reconnect status task (Phase 2)
- Storing readings and events, alerts lifecycle, history, charts, reports (Phase 3)
- Watchdog (`machine.WDT`), soak test, presentation-room calibration (Phase 4)
- UDP host discovery (EXT-04, v2), MQTT, OTA, cloud anything (Out of Scope)
- A parametric CAD model or tolerance coupon: superseded by the user's printed maqueta (D-01)

## Subsequent Slice Plan

Each later phase adds one vertical slice on top of this skeleton without changing its architectural decisions:

- Phase 2: A logged-in user watches the Sala live and switches it between Auto and Manual. The ESP32 and the simulator obey, including offline (the backend serves the config from the database through the same contract).
- Phase 3: The app records what the house did: stored readings and events, alerts with acknowledgement, sensor and global settings, history, charts, the printable report and the design artifacts.
- Phase 4: The maqueta is assembled and calibrated in the presentation room, and the documentation, slides, demo script and code freeze are finished.
