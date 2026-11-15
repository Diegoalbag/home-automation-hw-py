# Phase 1: Print Started and Hotspot Proven - Research

**Researched:** 2026-11-14
**Domain:** ESP32 + MicroPython 1.29 firmware, shared pure-Python rule engine, FastAPI/SQLAlchemy backend skeleton, phone-hotspot reachability
**Confidence:** HIGH for laptop-side pieces and MicroPython source behavior (read or run this session); MEDIUM for anything that only the real board/phone can confirm (flagged `[ASSUMED]`)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Maqueta and roadmap scope**
- **D-01:** The maqueta is already printed by the user and is a single living room. Drop plan 01-01 (OpenSCAD model, tolerance coupon, slicer estimates). The OpenSCAD renders in DOC-02 ("maqueta design") become photos of the real maqueta plus a simple floor-plan sketch. ROADMAP.md Phase 1 criteria 1-2 and the Phase 1 plan list must be updated to match.
- **D-02:** Phase 1 should be re-planned as 2 plans: (a) hotspot and firmware network spike, plus `pins.py`; (b) sync contract, models with `schema.sql`, the shared engine with pytest, and the engine running on the breadboard. The planner may split differently if that's clearer.

**Sensors and hardware**
- **D-03:** The sensors are an **LDR** (analog, ADC1 pin, GPIO 32-39), a **PIR HC-SR501** (digital) and an **HC-SR04** ultrasonic (distance, via `machine.time_pulse_us`). No DHT. The drivers needed are `adc`, `digital` and `hcsr04`.
- **D-04:** HC-SR501 wiring: VCC on 5V/VIN, OUT (3.3 V logic) straight to a GPIO. Jumper on **H (repeat trigger)**, time-delay pot at minimum (~3 s), sensitivity pot at minimum. The firmware ignores the PIR for a ~60 s warm-up after boot. Hold time lives in software (the engine), not on the pot.
- **D-05:** HC-SR04 wiring: it runs on 5 V, so its ECHO output is 5 V. It needs a voltage divider (for example 1 kΩ / 2 kΩ) or a level shifter before the ESP32 GPIO. Put this in the `pins.py`/wiring notes. Readings that time out are treated as "no object" (out of range), not as an error that crashes the loop.
- **D-06:** **One light channel** for the living room: one GPIO through one transistor/MOSFET to the LED group (per the research decision on LED driving).
- **D-07:** The ESP32 variant is still unconfirmed. The first spike step runs `esptool chip-id`, and ADC1 pin choices follow the result.

**Data model**
- **D-08:** Keep the schema **generic** (rooms, sensors, rules tables, config-as-data, no sensor-specific `if` branches) and seed it with **one room**, "Sala", with its 3 sensors and 1 light. This keeps the ER diagram and documentation strong and leaves room to extend. — **Reversibility:** costly — the sync contract, seed, engine config shape and later UI all assume the generic rooms/sensors/rules model.

**Auto rule (engine semantics)**
- **D-09:** The default Auto rule for Sala: **light ON when it is dark (LDR) AND presence is detected (HC-SR04 distance < threshold OR PIR motion)**. The light stays ON for a **hold time** (N seconds, default about 20-30 s) after the last presence detection, and turns OFF once the hold expires or it is no longer dark.
- **D-10:** The engine must express "all of [required conditions] AND any of [presence triggers]". A flat any/all list isn't enough. The research config shape (`combine`, `rules[]`) is extended to support this, for example `require` (all) plus `trigger` (any) plus `hold_s`, or one level of grouping. The planner picks the concrete JSON shape and writes it into the sync contract. — **Reversibility:** costly — the config document shape is shared by firmware, simulator, backend and the Phase 2 rule editor.
- **D-11:** The LDR uses hysteresis (separate on/off thresholds) and a moving average. The light keeps a minimum on/off dwell time. The HC-SR04 threshold is a distance in cm (default about 10 cm, "hand in the room"), with a small median/average filter. All thresholds and the hold time are config values that the app can edit in Phase 2.
- **D-12:** The demo gesture is a hand entering the room, which the HC-SR04 detects reliably even when the hand is still. The PIR is a secondary motion trigger and a dashboard reading.

**Network and hotspot**
- **D-13:** The phone is not fixed. Firmware uses a **list of known Wi-Fi networks** (phone hotspot plus a backup) and a **backend host/IP setting changeable with one `mpremote` command**. The design works with iPhone (with "Maximize Compatibility" on, for 2.4 GHz) or Android (band set to 2.4 GHz). Secrets live in a device-side config file, not in committed code.

### Claude's Discretion
- Repository layout (`firmware/`, `shared/`, `backend/`, `tools/`, `docs/`), following `.planning/research/ARCHITECTURE.md` § Recommended Project Structure.
- Exact GPIO numbers in `pins.py`, chosen around ADC1, input-only and strapping-pin constraints once the chip variant is known.
- The concrete JSON shape for the require/trigger/hold rule (D-10), and default numeric values for thresholds, hysteresis, dwell and hold.
- Whether the firmware HTTP client is the micropython-lib `aiohttp` client or a small `asyncio.open_connection` HTTP/1.0 helper. Settle this in the spike.

### Deferred Ideas (OUT OF SCOPE)
- Updating ROADMAP.md and REQUIREMENTS.md to reflect the single-room, already-printed maqueta (MAQ-01/MAQ-02 satisfied by the user's print; MAQ-03's "no light bleed between rooms" no longer applies; DOC-02's "OpenSCAD renders" become photos). Do this with `/gsd-phase` edit or during plan-phase.

Also out of this phase (CONTEXT `<domain>`): login, dashboard, Auto/Manual from the app, offline config persistence and reconnect (Phase 2), alerts, history and reports (Phase 3).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| MAQ-01 | Parametric OpenSCAD modular house | Satisfied by the user's own print (D-01). Record as a decision in the plan/ROADMAP edit; no code. |
| MAQ-02 | Tolerance-test print | Same: satisfied by the user's print (D-01). No code. |
| MAQ-04 | ESP32 connects to the laptop over the real phone hotspot from a cold boot, firewall allowing it | Sections "Network spike" and "Pattern 2/3", Pitfalls 1-4, Verification Map SC3. `httpmini.py` helper verified against uvicorn 0.54.0 over a LAN IP. |
| DEV-01 | ESP32 reads sensors and switches the light by the Auto rule without flicker (hysteresis, min on/off) | Sections "Shared engine" and "Config document"; `engine.py` prototype passes 8 pytest cases on CPython 3.14.7; drivers/pins sections. |
| DATA-03 | Database holds users, rooms, sensors, rules, configuration, readings, events, alerts; schema exported as `schema.sql` | Section "Database schema": SQLAlchemy 2.1.8 models run, partial unique index and FK enforcement verified, `sqlite3 .schema` export works. **Superseded 2026-11-14 by the user's decision (Open Question 3):** the target is a local PostgreSQL server; the models stay, the dialect-specific parts change (see the note at the top of "Database schema"). |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

Source: `/Users/diegoalba/Documents/home-automation-hw-py/.claude/CLAUDE.md` and user global `~/.claude/CLAUDE.md`. The planner must treat these as locked.

- Solo developer, under one week: leanest path that meets the assignment.
- MicroPython **v1.29.0 stable** (not `v1.30.0-preview`); esptool 5.6.0 (hyphenated commands `write-flash`, `erase-flash`); mpremote 1.29.0.
- Python backend on the laptop, `0.0.0.0:8000`, **single uvicorn worker** (no `--workers N`), SQLite WAL, `PRAGMA foreign_keys=ON` on every connection.
- LDR on **ADC1 pins (GPIO 32-39)** only; ADC2 pins raise an exception while Wi-Fi is active.
- Never use blocking `requests`/`urequests` in the asyncio loop; never rely on mDNS (`casa.local`) from the ESP32; no CDN assets; no cloud IoT.
- `main.py` catches everything at top level and `machine.reset()`s after a delay (see Pitfall 6 for the one exception: do not swallow `KeyboardInterrupt`).
- No Alembic: schema changes = delete the `.db` and re-seed; `sqlite3 casa.db .schema > docs/schema.sql` is the DATA-03 deliverable.
- **Superseded 2026-11-14 (user decision, Open Question 3):** the two SQLite bullets above no longer apply. The database is a local PostgreSQL server (Homebrew service, offline at the defense) reached through SQLAlchemy 2.1.8 + psycopg 3; no pragmas (PostgreSQL enforces foreign keys natively); still no Alembic (reset = drop and recreate the tables, then re-seed); the deliverable is `pg_dump --schema-only --no-owner` into `docs/schema.sql`. `.claude/CLAUDE.md` still describes SQLite and is stale on this point.
- Docs/UI in Spanish (not in scope this phase except contract text, which may be English-or-Spanish; the formal docs come later).
- User global: never run `git commit` without the user's explicit approval for that specific commit. Research agents here must not commit.
- GSD workflow enforcement: file changes go through a GSD command (`/gsd-execute-phase`), not direct edits.

## Summary

Phase 1 is now a pure software-foundation phase. The maqueta is already printed (D-01), so the work is: (1) prove the ESP32 reaches the laptop over the real phone hotspot, (2) write the sync contract and config document, (3) build the generic SQLAlchemy schema and export `schema.sql`, and (4) build `shared/engine.py` and run it on the breadboard with the real LDR, PIR and HC-SR04.

Four findings change the plan versus the earlier research, all established this session by reading MicroPython 1.29.0 source or running code:
1. **Use a ~50-line `asyncio.open_connection` HTTP/1.0 helper, not `aiohttp`.** It was run on CPython 3.14.7 against uvicorn 0.54.0 over the laptop's LAN IP (not loopback): GET, POST with JSON and a header, 401, 422 all parsed; a black-holed host timed out in exactly the `wait_for` budget while a concurrent ticker task stalled at most 1 ms. The helper is testable on the laptop, `aiohttp` is not. On MicroPython, `StreamWriter.close()` is a **no-op**; only `await writer.wait_closed()` closes the socket.
2. **The engine needs a `require` (all) + `trigger` (any) + `hold_s` shape, plus `min_on_s`/`min_off_s`.** A prototype with that shape passes 8 pytest cases on 3.14.7. Writing it exposed a real bug class: if the dwell clock starts at boot, the first turn-on is delayed by `min_off_s`. Initial state must be "off, no dwell clock".
3. **`wlan.scan()` blocks the whole interpreter** (`esp_wifi_scan_start(&config, 1)`), and `.local` hostnames trigger a blocking 5 s mDNS query inside `getaddrinfo`. Firmware must connect by trying known networks in order (no steady-state scan) and use an IP literal for the backend.
4. **Environment traps on this Mac:** `uv`'s newest Python is 3.15.2 (STACK.md is verified on 3.14.7: pin it); AirPlay owns port 5000 (8000 is free); the macOS application firewall is currently **disabled** (state 0), so a passing firewall test today proves nothing about the defense-day state.

**Primary recommendation:** Write the contract and `shared/engine.py` + tests first (laptop-only, no hardware), while the human does `esptool chip-id`, flashing and the hotspot test in parallel. Then run the engine on the breadboard using a baked-in default config that is the same JSON file the pytest suite loads.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Sensor reading + filtering | ESP32 firmware (drivers) | `shared/engine.Filter` | Hardware access is device-only; filter math is shared so tests cover it |
| Auto/Manual light decision | `shared/engine.py` (runs on ESP32) | Backend never decides | Required for "keeps working offline" |
| Config document shape | Contract doc (`docs/contract.md`) | Backend `build_device_config()` (Phase 2) | One shape consumed by firmware, simulator, backend |
| Wi-Fi join + backend reachability | ESP32 firmware (`net.py`) | Laptop (bind 0.0.0.0, firewall) | Device initiates; laptop only listens |
| Network client (HTTP) | ESP32 `httpmini.py` | Backend `/ping`, `/api/device/sync` stub | Device-initiated, asyncio streams, hard timeout |
| Persistence of rules/rooms/sensors | Database (local PostgreSQL server; SQLite before the 2026-11-14 decision) | SQLAlchemy models | System of record; `schema.sql` is the deliverable |
| Secrets (Wi-Fi password, device token) | Device-side `device_config.json` (git-ignored) | Backend env/hash | Not in committed code (D-13) |
| Dashboard / login | none this phase | Phase 2 | Out of scope |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| MicroPython ESP32_GENERIC | 1.29.0 (`ESP32_GENERIC-20260824-v1.29.0.bin`) | Firmware | `[CITED: STACK.md]`; `brew info micropython` also reports stable 1.29.0 this session |
| esptool | 5.6.0 (PyPI, 2026-10-15) | `chip-id`, `erase-flash`, `write-flash` | `[VERIFIED: pypi.org JSON this session]` |
| mpremote | 1.29.0 (PyPI, 2026-08-24) | Copy files, run scripts, set host | `[VERIFIED: pypi.org JSON this session]` |
| Python | 3.14.7 (`/opt/homebrew/bin/python3.14`) | Backend + tests | `[VERIFIED: uv python list this session]`; a venv created with `uv venv --python 3.14` reported `3.14.7` |
| FastAPI | 0.162.2 pinned (latest on PyPI is 0.162.7, released 2026-11-13) | `/ping` + sync stub | Installed and ran this session at 0.162.2; pin it |
| uvicorn | 0.54.0 | ASGI server | Ran this session with `--host 0.0.0.0 --port 8000` (plain `uvicorn`, h11) |
| SQLAlchemy | 2.1.8 (2026-11-04) | Generic models, `create_all` | Models + partial unique index ran this session |
| pytest | 9.2.0 (2026-10-27) | Engine + schema tests | Ran this session |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pydantic | 2.14.3 (comes with FastAPI) | Validate the sync stub body | Already pulled in |
| httpx2 | 2.16.0 | Starlette `TestClient` transport | Only if a `/ping` TestClient test is written (STACK.md: Starlette 1.x deprecates `httpx`) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `httpmini.py` helper | micropython-lib `aiohttp` via `mip` | Needs a `mip` install on the device (internet at install time), more files and RAM, no timeout parameter. Not testable on the laptop. Rejected. |
| `uvicorn` | `uvicorn[standard]` | STACK.md names `[standard]`; the HTTP/1.0 device path was only verified on plain uvicorn (h11). If `[standard]` (httptools) is used, re-run the `curl --http1.0` check. |
| Dev-group tools | `uv tool install esptool mpremote` | Global install is fine too; dev-group pins reproduce on the defense laptop. |

**Installation (laptop):**
```bash
cd /Users/diegoalba/Documents/home-automation-hw-py
uv init --bare --python 3.14          # then edit pyproject: requires-python = ">=3.14,<3.15"
uv python pin 3.14
uv add "fastapi==0.162.2" "uvicorn==0.54.0" "sqlalchemy==2.1.8"
uv add --dev pytest esptool==5.6.0 mpremote==1.29.0
```
`uv` 0.10.2 is installed. Without the pin, `uv` resolves `python3` to **3.15.2** on this machine `[VERIFIED: uv python list]`, and no package in STACK.md was verified on 3.15.

## Package Legitimacy Audit

Seam run: `gsd-tools query package-legitimacy check --ecosystem pypi fastapi uvicorn sqlalchemy pytest httpx2 esptool mpremote`.

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| fastapi | PyPI | mature (latest 2026-11-13) | unknown (PyPI exposes none) | github.com/fastapi/fastapi | SUS (too-new, unknown-downloads) | Flagged: pin 0.162.2 |
| uvicorn | PyPI | mature (latest 2026-09-25) | unknown | github.com/Kludex/uvicorn | SUS (unknown-downloads) | Flagged |
| sqlalchemy | PyPI | mature (latest 2026-11-04) | unknown | sqlalchemy.org | SUS (too-new, unknown-downloads) | Flagged: pin 2.1.8 |
| pytest | PyPI | mature (latest 2026-10-27) | unknown | github.com/pytest-dev/pytest | SUS (too-new, unknown-downloads) | Flagged |
| httpx2 | PyPI | first upload 2026-05-11, 22 releases | unknown | github.com/pydantic/httpx2 | SUS (too-new, unknown-downloads) | Flagged; optional this phase |
| esptool | PyPI | first upload 2016-04-21, 95 releases | unknown | github.com/espressif/esptool | SUS (unknown-downloads) | Flagged |
| mpremote | PyPI | first upload 2021-05-06, 23 releases | unknown | github.com/micropython/micropython | SUS (unknown-downloads) | Flagged |
| psycopg | PyPI | first upload 2021-08-30, 66 releases; 3.3.9 released 2026-11-12; requires-python >=3.10, 3.14 classifier | unknown | github.com/psycopg/psycopg (homepage psycopg.org) | SUS (too-new, unknown-downloads) | Flagged: pin `psycopg[binary]==3.3.9` (added 2026-11-14 after the PostgreSQL decision) |
| psycopg-binary | PyPI | 3.3.9 released 2026-11-12, pulled by the `[binary]` extra; `cp314` macOS arm64 and x86_64 wheels exist | unknown | same project (psycopg.org) | SUS (too-new, unknown-downloads) | Flagged: comes with the pin above |

Second seam run (2026-11-14, planner revision): `gsd-tools query package-legitimacy check --ecosystem pypi psycopg psycopg-binary` returned SUS for both with reasons `too-new` and `unknown-downloads`; version, classifiers, wheel tags and first-upload date were read from `https://pypi.org/pypi/psycopg/json` and `https://pypi.org/pypi/psycopg-binary/json` the same day.

**Packages removed due to SLOP verdict:** none.
**Packages flagged SUS:** all seven of the first run, plus psycopg and psycopg-binary from the second. Every SUS reason is a heuristic artifact: PyPI exposes no download counts (`unknown-downloads`) and "too-new" keys on the latest *release* date, not the project age. All seven are long-running upstream projects with official source repos. Package names come from STACK.md, not from a registry search, so they are tagged `[CITED: STACK.md]`, not `[VERIFIED]`. **The planner should add one `checkpoint:human-verify` before the first `uv add`** (a single combined check of the exact pins above, which were all installed and run this session), not one per package.

## Architecture Patterns

### System Architecture Diagram (Phase 1 scope)

```
                     LAPTOP (macOS, uv venv, Python 3.14.7)
  ┌──────────────────────────────────────────────────────────────────┐
  │ uvicorn backend.app.main:app --host 0.0.0.0 --port 8000          │
  │   GET  /ping                  -> {"ok":true,...}   (spike)       │
  │   POST /api/device/sync (stub)-> {"config_version":0,...}        │
  │   access log line = cold-boot evidence (client IP + path)        │
  │ SQLite casa.db  <-- SQLAlchemy models + seed (Sala, 3 sensors)   │
  │ shared/engine.py + shared/sala_config.json <-- pytest            │
  └───────────────▲──────────────────────────────────────────────────┘
                  │ HTTP/1.0 over phone hotspot (ESP32 initiates; ~172.20.10.x on iPhone)
  ════════════════╪════════ phone hotspot, 2.4 GHz, WPA2 ═════════════
                  │
  ┌───────────────┴──────────────────────────────────────────────────┐
  │ ESP32 (MicroPython 1.29.0)                                       │
  │ main.py: safe window -> try: app.run() except Exception: reset   │
  │  ┌─ control_loop (100 ms) ──────────────────────────────────┐    │
  │  │ drivers.read() -> Filter.push -> values{id:float|None}   │    │
  │  │ engine.evaluate(room, values, state, now_ms) -> (on,why) │    │
  │  │ Pin(LIGHT).value(on)  ; log transitions + max_gap_ms     │    │
  │  └──────────────────────────────────────────────────────────┘    │
  │  ┌─ net_task (never awaited by control_loop) ───────────────┐    │
  │  │ connect known SSIDs in order (no scan) -> got IP         │    │
  │  │ every 2 s: wait_for(httpmini.request(...), 3) ; log ok/err│   │
  │  └──────────────────────────────────────────────────────────┘    │
  │ device_config.json (git-ignored): networks[], backend_host, token│
  └──────────────────────────────────────────────────────────────────┘
    LDR (GPIO34, ADC1) · PIR HC-SR501 OUT (GPIO27) · HC-SR04 TRIG 25 / ECHO 26 via divider
    LIGHT GPIO23 -> 1 kΩ -> NPN/MOSFET -> LED group on 5 V
```

### Recommended Project Structure
```
home-automation-hw-py/
├── pyproject.toml            # requires-python ">=3.14,<3.15"; [tool.pytest.ini_options] pythonpath=["."], testpaths=["tests"]
├── .python-version           # 3.14
├── .gitignore                # .venv, __pycache__, *.db*, .env, firmware/device_config.json
├── shared/
│   ├── engine.py             # NO imports at all. Copied to the device as :engine.py
│   ├── engine_cases.py       # plain-assert test_* functions; no pytest import (runs on device too)
│   └── sala_config.json     # the config document example = default config = test fixture
├── firmware/
│   ├── main.py               # safe window + top-level guard
│   ├── app.py                # control_loop + net_task
│   ├── pins.py               # single pin source (also imported by backend seed)
│   ├── drivers.py            # adc, digital, hcsr04 + make(sensor_cfg) registry
│   ├── net.py                # known-network connect
│   ├── httpmini.py           # HTTP/1.0 helper (identical file runs on CPython)
│   ├── clock.py              # monotonic non-wrapping now_ms()
│   └── device_config.example.json   # committed; real one is git-ignored
├── backend/app/
│   ├── main.py               # FastAPI: /ping, POST /api/device/sync stub
│   ├── models.py             # SQLAlchemy 2.1 models
│   ├── db.py                 # make_engine() with PRAGMAs
│   └── seed.py               # Sala + 3 sensors + 1 light + demo user optional
├── tests/                    # test_engine.py, test_models.py, test_httpmini.py
├── tools/                    # deploy + set-host wrapper, myip.sh
└── docs/                     # contract.md, schema.sql, evidence/
```

### Pattern 1: Shared engine is import-free and clock-injected
**What:** `engine.py` has zero `import` lines. Time arrives as `now_ms`; config and readings are plain dicts/lists.
**Why:** The same file runs on MicroPython (device), CPython (pytest, Phase 2 simulator). A guard test reads the file and fails on any `import`, `dataclass`, `typing`, `f"` or `deque`.
**MicroPython-safe rules (checked by reading; not yet run on MicroPython, see Open Questions):**
- No `dataclasses`, `typing`, `collections.deque(maxlen=)` (MicroPython `deque` has a different constructor), `statistics`, `from __future__`, f-strings, or type annotations. Use `"%s" % x`, lists, dicts.
- Time: the firmware's `clock.now_ms()` accumulates `time.ticks_diff` into a **non-wrapping** int, so the engine uses plain subtraction. (`ticks_ms()` wraps; do not pass it raw.)
- ESP32 floats are single-precision `[ASSUMED]`: tests compare filtered values with `pytest.approx`, and thresholds should not depend on 1e-7 differences.
- Return reason **codes**, not Spanish text (`manual`, `default`, `auto:trigger`, `auto:hold`, `auto:idle`, `auto:dwell`). The UI builds "Auto: luminosidad 120 < umbral 300" in Phase 2.

**Engine (prototype; 8 pytest cases pass on CPython 3.14.7 this session; not yet run on MicroPython):**
```python
# shared/engine.py  -- no imports. MicroPython 1.29 + CPython 3.14.
R_MANUAL = "manual"
R_DEFAULT = "default"
R_TRIGGER = "auto:trigger"
R_HOLD = "auto:hold"
R_IDLE = "auto:idle"
R_DWELL = "auto:dwell"


def new_state():
    # Start OFF with NO dwell clock: otherwise the first turn-on waits min_off_s after boot.
    return {"on": False, "changed_ms": None, "last_trig_ms": None, "c": {}}


def cond(c, v, prev):
    """One condition with hysteresis. v is None (stale sensor) -> keep prev."""
    if v is None:
        return prev
    op = c["op"]
    t = c["threshold"]
    h = c.get("hyst", 0)
    if op == "<":
        return v < (t + h if prev else t)     # active below t, released at >= t+h
    if op == "<=":
        return v <= (t + h if prev else t)
    if op == ">":
        return v > (t - h if prev else t)     # active above t, released at <= t-h
    if op == ">=":
        return v >= (t - h if prev else t)
    if op == "==":
        return v == t
    raise ValueError("op")


def _eval_group(items, values, cs, prefix):
    """Update memory for EVERY item (no short-circuit). Returns (all_true, any_true)."""
    all_t = True
    any_t = False
    i = 0
    for c in items:
        k = prefix + str(i)
        a = cond(c, values.get(c["sensor_id"]), cs.get(k, False))
        cs[k] = a
        all_t = all_t and a
        any_t = any_t or a
        i += 1
    return all_t, any_t


def _commit(st, on, now_ms):
    if st["on"] != on:
        st["on"] = on
        st["changed_ms"] = now_ms


def evaluate(room, values, st, now_ms):
    """-> (on, reason). now_ms: monotonic, non-wrapping int. Mutates st."""
    if room.get("mode") == "manual":
        on = bool(room.get("manual_on"))
        _commit(st, on, now_ms)               # manual bypasses dwell (user action)
        return on, R_MANUAL
    auto = room.get("auto")
    if not auto:
        on = bool(room.get("default_on"))
        _commit(st, on, now_ms)
        return on, R_DEFAULT
    cs = st["c"]
    req_ok, _ = _eval_group(auto.get("require", ()), values, cs, "q")
    trig = auto.get("trigger", ())
    _, hit = _eval_group(trig, values, cs, "t")
    if not trig:
        hit = True                            # no triggers: presence not required
    if req_ok and hit:
        st["last_trig_ms"] = now_ms           # refresh hold only while required conds hold
    lt = st["last_trig_ms"]
    held = req_ok and lt is not None and (now_ms - lt) < auto.get("hold_s", 0) * 1000
    if req_ok and hit:
        want, reason = True, R_TRIGGER
    elif held:
        want, reason = True, R_HOLD
    else:
        want, reason = False, R_IDLE
    cur = st["on"]
    if want != cur and st["changed_ms"] is not None:
        need = auto.get("min_on_s" if cur else "min_off_s", 0) * 1000
        if now_ms - st["changed_ms"] < need:
            want, reason = cur, R_DWELL
    _commit(st, want, now_ms)
    return want, reason


class Filter:
    """Moving average (median=False) or median of the last n samples. List ring, no deque."""
    def __init__(self, n=1, median=False):
        self.n = n
        self.median = median
        self.buf = []

    def push(self, x):
        b = self.buf
        b.append(x)
        if len(b) > self.n:
            b.pop(0)
        if self.median:
            s = sorted(b)
            return s[len(s) // 2]
        return sum(b) / len(b)
```
**Semantics fixed by this shape (put in the contract):** `require` = all must be active; `trigger` = any; ON while `require` all active and (a trigger is active or `hold_s` has not elapsed since the last time both held); not-dark switches OFF immediately (subject to `min_on_s`); stale (`None`) readings keep the previous condition state; `min_on_s`/`min_off_s` block a change until that long after the last change; Manual ignores everything and bypasses dwell.

### Pattern 2: Config document (D-10) - propose exactly this
Hysteresis is expressed as `threshold` + `hyst` (not separate on/off numbers) so it maps 1:1 to the `rules.threshold`/`rules.hysteresis` columns and to the CTRL-03 wording "(sensor, comparison, threshold, hysteresis)". For `<`: active below `threshold`, released at `>= threshold + hyst`. For `>`: active above `threshold`, released at `<= threshold - hyst`. `==` ignores `hyst`.

```json
{
  "version": 1,
  "sync_ms": 1000,
  "sensors": [
    {"id": 1, "driver": "adc", "pin": 34, "poll_ms": 200, "deadband": 500,
     "params": {"atten": "11db", "oversample": 16, "smooth": 8}},
    {"id": 2, "driver": "digital", "pin": 27, "poll_ms": 100, "deadband": 0,
     "params": {"warmup_s": 60, "smooth": 1}},
    {"id": 3, "driver": "hcsr04", "pin": 25, "poll_ms": 150, "deadband": 1,
     "params": {"echo_pin": 26, "timeout_us": 12000, "max_cm": 200, "smooth": 3, "median": true}}
  ],
  "rooms": [
    {"id": 1, "name": "Sala", "light": {"pin": 23, "active_high": true},
     "mode": "auto", "manual_on": false, "default_on": false,
     "auto": {
       "require": [{"sensor_id": 1, "op": "<", "threshold": 16000, "hyst": 4000}],
       "trigger": [{"sensor_id": 3, "op": "<", "threshold": 10, "hyst": 4},
                   {"sensor_id": 2, "op": "==", "threshold": 1, "hyst": 0}],
       "hold_s": 25, "min_on_s": 3, "min_off_s": 1
     }}
  ]
}
```
- Default numbers are **placeholders** `[ASSUMED]`: LDR wired 3V3 -> LDR -> node -> 10 kΩ -> GND (brighter = higher), `read_u16()` 0-65535, so "dark" is `<`. Capture covered/uncovered raw values in the spike and set `threshold` at the midpoint and `hyst` at about 25% of the gap. Final calibration is MAQ-05 (Phase 4).
- `min_off_s` is 1, not 2+: a longer value makes the demo hand gesture feel laggy.
- Sensor filter settings live in `params` (`smooth`, `median`) so the DB `sensors` table stays generic. `deadband` is the send/store throttle (Phase 3).
- One document, three consumers: `shared/sala_config.json` is the pytest fixture, the firmware baked-in default (copied to the device), and the contract's worked example.
- DB mapping: `rooms.hold_s/min_on_s/min_off_s` columns; `rules.role` in (`require`,`trigger`); `rules.position` orders them; `sensors.params_json` holds `params`.

### Pattern 3: Sync contract (write to `docs/contract.md`)
Names per SUMMARY.md conflict resolution #4: one endpoint `POST /api/device/sync`, header `X-Device-Token`, ARCHITECTURE field names.
```
POST /api/device/sync          X-Device-Token: <secret>        (HTTP/1.0, Connection: close)
-> {"device_id":"esp32-01","config_version":7,"uptime_ms":183000,"heap_free":81234,
    "readings":[{"sensor_id":1,"value":412.0,"age_ms":40}],
    "lights":[{"room_id":1,"on":true,"reason":"auto:trigger"}],
    "events":[{"type":"boot","age_ms":120000}]}
<- 200 {"server_time":"2026-11-14T21:00:00Z","config_version":8,"config":{...}}   # "config" omitted when versions match
<- 401 on bad token; 422 on bad body. Device ignores any non-200 and keeps running its current config.
```
Rules to state: server stamps time (`age_ms`); the device never sends wall-clock time; manual state is part of the config (`mode`, `manual_on`) and bumps `version`; the config is always replaced whole; keep requests and responses under ~4 KB (the helper caps the response at 4096 bytes: raise `max_resp` deliberately if the config grows).

### Pattern 4: Firmware loop shape (control never awaits the network)
```python
# firmware/main.py
import time, machine
time.sleep_ms(1500)            # safe window: mpremote can Ctrl-C into the REPL
try:
    import app
    app.run()                   # asyncio.run(...)
except Exception as e:          # NOT BaseException/bare except: KeyboardInterrupt must pass (Pitfall 6)
    print("fatal", repr(e))
    time.sleep(5)
    machine.reset()
```
```python
# firmware/app.py (shape)
async def control_loop(cfg, drivers, filters, state):
    last = clock.now_ms(); max_gap = 0; ticks = 0
    while True:
        now = clock.now_ms()
        for s in drivers: s.poll(now)            # each driver respects its own poll_ms
        values = {sid: f.last for sid, f in filters.items()}   # None until first sample
        on, why = engine.evaluate(room, values, state, now)
        light.value(on if active_high else not on)
        max_gap = max(max_gap, now - last); last = now; ticks += 1
        await asyncio.sleep_ms(100)

async def net_task(dev):
    await net.connect_known(dev["networks"])      # connect() + poll status with sleep_ms(250), 15 s deadline each
    while True:
        try:
            st, _ = await httpmini.request(dev["backend_host"], dev["backend_port"], "GET", "/ping", timeout_s=3)
            print("ping", st)
        except Exception as e:                    # includes asyncio TimeoutError, OSError
            print("ping fail", repr(e)); gc.collect()
        await asyncio.sleep(2)
```

### Anti-Patterns to Avoid
- **`wlan.scan()` in steady state.** It blocks the interpreter for the whole scan. Connect to known SSIDs in order; scan once at boot for diagnostics only.
- **Hostnames for the backend.** `getaddrinfo` is blocking, and any name ending `.local` runs a blocking mDNS query with a 5000 ms timeout. Use the IP literal.
- **`except BaseException` / bare `except` in `main.py`.** `asyncio.CancelledError` is a `BaseException` in MicroPython's asyncio core and `KeyboardInterrupt` is too; swallowing them locks you out of the board.
- **Judging the hotspot test from the phone browser alone.** The phone is the AP; phone-to-laptop does not exercise client-to-client isolation. The ESP32-to-laptop request is the real test.
- **Sensor-specific branches in the engine or the models.** No `if sensor == "ldr"`.

## Network spike (focus 1, 5, 6)

**HTTP helper (final recommendation: own helper).** File `firmware/httpmini.py` below runs unchanged on CPython 3.14.7 and was exercised against `uvicorn==0.54.0 --host 0.0.0.0` via the laptop's LAN IP `192.168.12.24`. Output this session:
```
GET (200, {'ok': True, ...})
POST (200, {'config_version': 0, 'server_time': 'x'})
POST bad token (401, {'detail': 'Unauthorized'})
POST bad body (422, {...})
blackhole -> TimeoutError 1.0 s          # 10.255.255.1, timeout_s=1
refused -> ConnectionRefusedError 0.0 s
worst ticker stall (s): 0.001            # concurrent asyncio task kept running
uvicorn log: 192.168.12.24:65498 - "GET /ping HTTP/1.0" 200 OK
```
```python
# firmware/httpmini.py  (verified on CPython 3.14.7; MicroPython behavior per source reading)
import asyncio
try:
    import json
except ImportError:
    import ujson as json

async def _exchange(host, port, req, max_resp):
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(req)
        await writer.drain()
        buf = b""
        while len(buf) < max_resp:
            chunk = await reader.read(512)
            if not chunk:
                break
            buf += chunk
        return buf
    finally:
        writer.close()                  # no-op on MicroPython
        await writer.wait_closed()      # actually closes the socket on MicroPython

def _parse(buf):
    head, sep, body = buf.partition(b"\r\n\r\n")
    if not sep:
        raise ValueError("bad response")
    return int(head[9:12].decode()), body

async def request(host, port, method, path, obj=None, headers=None, timeout_s=3, max_resp=4096):
    """Returns (status, parsed_json_or_None). Raises OSError/ValueError/TimeoutError."""
    body = b""
    extra = ""
    if obj is not None:
        body = json.dumps(obj).encode()
        extra = "Content-Type: application/json\r\nContent-Length: %d\r\n" % len(body)
    if headers:
        for k in headers:
            extra += "%s: %s\r\n" % (k, headers[k])
    head = "%s %s HTTP/1.0\r\nHost: %s:%d\r\n%sConnection: close\r\n\r\n" % (
        method, path, host, port, extra)
    buf = await asyncio.wait_for(_exchange(host, port, head.encode() + body, max_resp), timeout_s)
    status, rbody = _parse(buf)
    return status, (json.loads(rbody.decode()) if rbody else None)
```
MicroPython facts behind it `[VERIFIED: micropython v1.29.0 source read this session]`:
- `extmod/asyncio/stream.py`: `def close(self):\n        pass` and `async def wait_closed(self):\n        # TODO yield?\n        self.s.close()`. So `writer.close()` alone leaks the socket; the `finally` above is mandatory.
- `read(n)` with `n >= 0` returns the first chunk (`if n >= 0: return r2`), so a loop to EOF with a cap is correct; `open_connection` has the comment `# TODO this is blocking!` on `socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0]`, then `s.setblocking(False)` and ignores only `EINPROGRESS` on `connect`.
- `extmod/asyncio/funcs.py`: `wait_for` runs `aw` in a runner task and on timeout does `runner_task.cancel()`, `await runner_task`, `raise core.TimeoutError`; `core.TimeoutError` is `class TimeoutError(Exception)` and `CancelledError` is `class CancelledError(BaseException)`. Catch `Exception` for the timeout; `asyncio.TimeoutError` also resolves because `asyncio/__init__.py` does `from .core import *`.
- `ports/esp32/modsocket.c`: `{ MP_ROM_QSTR(MP_QSTR___del__), MP_ROM_PTR(&mp_stream_close_obj) }`, so a socket abandoned by a cancelled `open_connection` is closed when garbage-collected; call `gc.collect()` in the failure path. Also `#define MICROPY_HW_ENABLE_MDNS_QUERIES      (1)` in `ports/esp32/mpconfigport.h` and `#define MDNS_QUERY_TIMEOUT_MS (5000)` in `modsocket.c`: `.local` names resolve via a blocking mDNS query. (This contradicts STACK.md's "mDNS client resolution undocumented"; it exists, but the 5 s block makes it unsuitable for the hot path. Keep IP literals; a `.local` fallback could be tried in Phase 2 off the control path.)
- `ports/esp32/network_wlan.c`: `esp_wifi_scan_start(&config, 1)` (block = 1) so `scan()` blocks. `reconnects` config: `conf_wifi_sta_reconnects = (reconnects == -1) ? 0 : reconnects + 1;` and quickref says the default retries forever.

**Wi-Fi known-network connect (no scan):**
```python
# firmware/net.py (shape; hardware behavior not run)
import network, asyncio
async def connect_known(networks, per_net_s=15):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.config(pm=network.WLAN.PM_NONE)          # PITFALLS 8: lower latency
    while not wlan.isconnected():
        for n in networks:                          # ordered: phone hotspot, backup
            wlan.connect(n["ssid"], n["password"])
            for _ in range(per_net_s * 4):
                if wlan.isconnected():
                    return wlan
                await asyncio.sleep_ms(250)         # status codes: STAT_NO_AP_FOUND / STAT_WRONG_PASSWORD
            print("net fail", n["ssid"], wlan.status())
            wlan.disconnect()
    return wlan
```
`wlan.status()` constants documented: `STAT_IDLE`, `STAT_CONNECTING`, `STAT_WRONG_PASSWORD`, `STAT_NO_AP_FOUND`, `STAT_CONNECT_FAIL`, `STAT_GOT_IP` `[CITED: docs.micropython.org/en/latest/library/network.WLAN.html]`. Log them (and the boot-time scan SSID list, once) so a phone-side failure is diagnosable from serial in seconds.

**Device config (D-13), secrets out of git:** `firmware/device_config.json` is git-ignored; commit `device_config.example.json`:
```json
{"device_id": "esp32-01", "device_token": "CHANGE-ME",
 "backend_host": "172.20.10.2", "backend_port": 8000,
 "networks": [{"ssid": "casa-demo", "password": "CHANGE-ME"},
              {"ssid": "backup-ssid", "password": "CHANGE-ME"}]}
```
**One-command host update** (single `mpremote` invocation; wrap in `tools/set_host.sh`):
```bash
uv run mpremote exec "import json;c=json.load(open('device_config.json'));c['backend_host']='172.20.10.2';json.dump(c,open('device_config.json','w'))"
```
(The alternative is `uv run mpremote fs cp firmware/device_config.json :device_config.json`, which is also one command and is what you use after editing the whole file.)

**Deploy (engine copied to device root, so `import engine` works):**
```bash
uv run mpremote fs cp shared/engine.py shared/engine_cases.py shared/sala_config.json firmware/*.py firmware/device_config.json : + reset
```
Syntax from the mpremote docs: `fs cp [-rf] <src...> <dest>` with `:` marking the remote side, `+` ends the argument list, hashes skip unchanged files, `reset` is a hard reset `[CITED: docs.micropython.org/en/latest/reference/mpremote.html]`. For fast iteration use `uv run mpremote mount firmware exec "import app; app.run()"` (no copy), and use flash copy only for the cold-boot test. `sys.path` on the ESP32 port including `''` and `/lib` is `[ASSUMED]`: confirm with `uv run mpremote exec "import sys; print(sys.path)"` as the first spike command; if `''` is absent, copy `engine.py` to `:lib/engine.py` instead (create `lib` with `exec "import os; os.mkdir('lib')"` guarded by try, since `fs mkdir` on an existing dir errors `[ASSUMED]`).

**Laptop side:**
```bash
uv run uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
ipconfig getifaddr en0                       # laptop IP on the hotspot (192.168.12.24 on the home LAN today)
curl --http1.0 -sS http://<laptop-ip>:8000/ping       # from the LAPTOP's LAN IP, not localhost
# then, from the phone browser on the hotspot: http://<laptop-ip>:8000/ping
```
- Port 8000 is free; **5000 is held by ControlCenter (AirPlay)** `[VERIFIED: lsof this session]`.
- macOS firewall: `/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate` returned `Firewall is disabled. (State = 0)` `[VERIFIED this session]`. With it disabled no prompt appears and the test cannot expose a blocking problem. Run the real test with the firewall in the state it will have at the defense. If enabled: `sudo /usr/libexec/ApplicationFirewall/socketfilterfw --add "$(python3 -c 'import os,sys;print(os.path.realpath(sys.executable))')"` then `--unblockapp` with the same path, run from the venv python. The real listening binary (the framework `Python.app`, not the venv symlink) is `[ASSUMED]`; the check is whether the ESP32 request lands, not what the list shows. Fallback per PITFALLS: turn the firewall off for the defense and note it in the documentation.
- Backend startup should print the reachable URL(s) (PITFALLS 2). `ipconfig getifaddr en0` is macOS-specific, which is fine for this laptop.

## Hardware drivers and pins (focus 4)

**Classic ESP32 default map (pins.py), used until `esptool chip-id` says otherwise (D-07):**

| Signal | GPIO | Why |
|--------|------|-----|
| LDR divider node | 34 | ADC1_CH6, input-only is fine for an analog divider; alternatives 35, 32, 33 `[CITED: quickref: "ADC block 1 uses pins 32-39"]` |
| PIR HC-SR501 OUT | 27 | Plain digital; ADC2 pin but used digitally (allowed) |
| HC-SR04 TRIG | 25 | Output; no boot role |
| HC-SR04 ECHO | 26 | Input via 1 kΩ/2 kΩ divider (5 V -> 3.33 V) |
| Light driver (to transistor base through 1 kΩ) | 23 | No boot role, not flash |

Avoid: 0, 2, 5, 12, 15 (strapping), 6-11 (flash), and **16/17**: the ESP32 quickref says `"Pins 6, 7, 8, 11, 16, and 17 are used for connecting the embedded flash, and are not recommended for other uses"`, while PITFALLS.md lists 16/17 as safe outputs. Treat the quickref as authoritative and keep 16/17 free. 34-39 are input-only with no pull-ups (per the same page). ADC2 pins (0, 2, 4, 12-15, 25-27) raise on analog reads when Wi-Fi is active; 25/26/27 are used here **only digitally**. If `chip-id` reports S3/C3/S2, redo the table from that chip's docs `[ASSUMED]`; flash offset also differs (STACK.md: classic at `0x1000`, S3/C3 at `0x0`).

**Drivers (hardware not run; API facts cited):**
```python
# firmware/drivers.py (shape)
from machine import Pin, ADC, time_pulse_us
import time

class Adc:                                  # LDR
    def __init__(self, pin, oversample=16, **_):
        self.a = ADC(Pin(pin), atten=ADC.ATTN_11DB)     # ATTN_11DB exists in machine_adc.c
        self.n = oversample
    def read(self):
        t = 0
        for _ in range(self.n):
            t += self.a.read_u16()          # documented 0-65535
        return t / self.n

class Digital:                              # PIR
    def __init__(self, pin, warmup_s=0, **_):
        self.p = Pin(pin, Pin.IN)
        self.t0 = time.ticks_ms(); self.warm = warmup_s * 1000
    def read(self):
        if time.ticks_diff(time.ticks_ms(), self.t0) < self.warm:
            return 0.0                      # D-04: ignore PIR during warm-up
        return 1.0 if self.p.value() else 0.0

class Hcsr04:
    def __init__(self, pin, echo_pin, timeout_us=12000, max_cm=200, **_):
        self.trig = Pin(pin, Pin.OUT, value=0); self.echo = Pin(echo_pin, Pin.IN)
        self.to = timeout_us; self.max = max_cm; self.fails = 0
    def read(self):
        self.trig.value(0); time.sleep_us(5)
        self.trig.value(1); time.sleep_us(10); self.trig.value(0)
        t = time_pulse_us(self.echo, 1, self.to)
        if t < 0:                           # -2: no echo started, -1: pulse too long
            self.fails += 1
            return float(self.max)          # D-05: "no object", never raise
        return min(t / 58.3, float(self.max))
```
- `time_pulse_us(pin, pulse_level, timeout_us=1000000)` returns **-2** on timeout waiting for the pulse to start and **-1** on timeout during the measurement `[CITED: docs.micropython.org/en/latest/library/machine.html]`. Both map to "no object" (D-05). Keep a `fails` counter and print it: a miswired or unpowered HC-SR04 returns -2 forever and would otherwise look like a permanently empty room.
- `timeout_us=12000` is about 2 m round trip (cm = us / 58.3 at 343 m/s). It blocks the loop for at most 12 ms per read. A hand at under 10 cm gives a pulse under about 580 us.
- `ADC.read_u16()` on ESP32 is `raw << (16 - bits) | raw >> (2 * bits - 16)` `[VERIFIED: machine_adc.c]`, i.e. full-scale mapped to 0-65535. Use it unmodified so units match the docs.
- HC-SR501 `[CITED: CONTEXT D-04; datasheet behavior ASSUMED]`: VCC to 5 V/VIN, OUT is 3.3 V so straight to GPIO 27, jumper on H, both pots at minimum. A soft reset does not power-cycle the PIR, so the 60 s software ignore after a soft reset is cosmetic; it only matters after a true power cycle.
- Filters: LDR `smooth: 8` at 200 ms (about 1.6 s window); HC-SR04 `median` of 3 at 150 ms; PIR `smooth: 1`.
- LDR feedback (CONTEXT specifics): the LED must not light the LDR. Procedure for the plan: in the dark, log raw LDR with the LED off then on; the LDR `hyst` must exceed that delta, otherwise shield or re-aim the LDR.
- LED stage (D-06): GPIO23 -> 1 kΩ -> NPN base (BC337/2N2222) or logic-level MOSFET (gate with pull-down), LED group with per-LED resistors from 5 V; common ground. A single red/green LED may go direct on a GPIO for first bring-up only (PITFALLS 5).

## Database schema (focus 7)

> **Superseded in part on 2026-11-14 (user decision, Open Question 3): the database is PostgreSQL, not SQLite.** What still holds: the nine generic tables, the D-08/D-10 column changes, the CHECK constraints, the one-open-alert index (now `postgresql_where=`), the seed contents and "no Alembic". What changes: the `db.py` listing below (no connect listener, no pragmas: PostgreSQL enforces foreign keys natively; the URL comes from `DATABASE_URL` with the `postgresql+psycopg://` driver); timestamp defaults become `func.now()` on timezone-aware columns; boolean defaults must be `true()`/`false()` (PostgreSQL rejects an integer default on a boolean column); seeding explicit ids needs a `setval` on the id sequences; the export becomes `pg_dump --schema-only --no-owner` into `docs/schema.sql`. Environment fact checked the same day: Homebrew `postgresql@14` 14.18 is installed and linked on this Mac (not running), so the `pg_dump`/`psql` first on PATH are version 14, and `pg_dump` refuses to dump a newer server. Plans call the `postgresql@18` (18.6) binaries by full path (`$(brew --prefix postgresql@18)/bin`). Plans 01-01 (setup gate) and 01-03 (models, seed, export) carry the details.

Source of truth = SQLAlchemy models; `docs/schema.sql` = `sqlite3 casa.db .schema > docs/schema.sql`. The ARCHITECTURE.md DDL is the target, with three generic-config changes for D-08/D-10: `rules.role` (`require`|`trigger`) and `rules.position`; `rooms.hold_s`, `rooms.min_on_s`, `rooms.min_off_s`; `sensors.valid_min`/`valid_max` (replaces `alert_min`/`alert_max` to match CTRL-04 wording) and `rules.then_on`/`rooms.combine` dropped. Everything below ran on SQLAlchemy 2.1.8 / SQLite 3.51.0 this session:
- `Base.metadata.create_all(engine)` produced 122 lines of DDL for 9 tables.
- The one-open-alert rule: `Index("uq_alert_open", Alert.type, func.coalesce(Alert.sensor_id, 0), func.coalesce(Alert.room_id, 0), unique=True, sqlite_where=text("status IN ('open','acknowledged')"))` emitted `CREATE UNIQUE INDEX uq_alert_open ON alerts (type, coalesce(sensor_id, 0), coalesce(room_id, 0)) WHERE status IN ('open','acknowledged');`. A second open alert of the same type failed with `UNIQUE constraint failed: index 'uq_alert_open'`.
- With the connect-listener below, an `Event(room_id=999)` failed with `FOREIGN KEY constraint failed`.
```python
# backend/app/db.py
from sqlalchemy import create_engine, event
def make_engine(url="sqlite:///casa.db"):
    eng = create_engine(url)
    @event.listens_for(eng, "connect")
    def _pragmas(dbapi, _):
        cur = dbapi.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()
    return eng
```
Model style that worked (excerpt; full set = users, devices, rooms, sensors, rules, settings, readings, events, alerts):
```python
class Rule(Base):
    __tablename__ = "rules"
    __table_args__ = (CheckConstraint("op IN ('<','<=','>','>=','==')", name="ck_rules_op"),
                      CheckConstraint("role IN ('require','trigger')", name="ck_rules_role"))
    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensors.id", ondelete="CASCADE"))
    role: Mapped[str]
    op: Mapped[str]
    threshold: Mapped[float]
    hysteresis: Mapped[float] = mapped_column(server_default=text("0"))
    position: Mapped[int] = mapped_column(server_default=text("0"))
    enabled: Mapped[int] = mapped_column(server_default=text("1"))
```
Use `server_default=text("0")`: the prototype used the string `"0"` and SQLite stored `DEFAULT '0'` (quoted). Seed (`backend/app/seed.py`): device `esp32-01` (store `token_hash = sha256(token)` from env, never the token), room Sala (`light_pin` from `pins.LIGHT`), sensors `ldr`/`pir`/`ultrasonico` with pins from `firmware/pins.py`, 3 rules (1 `require`, 2 `trigger`), `settings` rows `config_version=1`, `sync_ms=1000`. Plain-text columns and `sqlite3 .schema` output are the DATA-03 deliverable. If the course PDF mandates another DBMS (STACK.md open question), only the URL changes; the exported `schema.sql` would then be regenerated for that dialect.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Wi-Fi reconnect loop | Custom retry state machine | MicroPython default (`reconnects` retries forever) + `connect_known` at boot | Built in; Phase 2 only adds a status task |
| HTTP on the device | Hand-built socket client with blocking calls | `httpmini.py` on asyncio streams | Verified against uvicorn; testable on laptop |
| Request validation on the stub | Manual dict checks | pydantic model in FastAPI | 422 for free (verified) |
| Schema export | Hand-written DDL file | `sqlite3 casa.db .schema` | Cannot drift from models |
| One-open-alert rule | App-level check | partial unique index | Verified rejects duplicate |
| Hysteresis/dwell/hold | Per-sensor `if` chains | `engine.cond`/`evaluate` | One shared tested implementation |
| Device file sync / flashing | ampy/rshell/Arduino | `mpremote`, `esptool` | Official, version-matched |
| Cold-boot evidence | Screen recordings of serial | uvicorn access-log lines (client IP + timestamp) + device `netlog` | Machine-readable, copyable into `docs/evidence/` |

**Key insight:** every piece of logic here is either in `engine.py` (tested on CPython) or in one of the verified helpers. Hardware-only code (drivers, wifi) is kept thin and logged, because it can only be proven on the board.

## Common Pitfalls

### Pitfall 1: Stream `close()` is a no-op on MicroPython
**What goes wrong:** One leaked socket per failed/successful request; after dozens, all networking fails while the LED loop still runs.
**How to avoid:** `finally: writer.close(); await writer.wait_closed()` (as in `httpmini.py`); `gc.collect()` after any failure; log `gc.mem_free()`.
**Warning signs:** `OSError: [Errno 12] ENOMEM`/pings failing after N minutes with `mem_free` flat.

### Pitfall 2: Blocking calls on the control path
**What goes wrong:** `wlan.scan()` (block=1) and `.local`/DNS `getaddrinfo` freeze every task. `wait_for` cannot interrupt a blocking C call.
**How to avoid:** no scan outside boot diagnostics; IP literal; `max_gap_ms` instrumentation in the control loop, asserted small in the evidence run. `time_pulse_us` blocks up to `timeout_us` (12 ms): keep it short.

### Pitfall 3: Dwell clock started at boot delays the first turn-on
**What goes wrong:** With `on=None/changed_ms=0` the first ON waited `min_off_s`; found when the prototype's first test failed. The mirror bug: a first ON without a dwell clock turned OFF immediately.
**How to avoid:** initial state `on=False, changed_ms=None`; apply dwell only when `changed_ms` is set; set it on the first real change. Covered by `test_dark_and_hand_turns_on_then_hold_then_off` and `test_min_on_dwell`.

### Pitfall 4: Hotspot test passes for the wrong reason
**What goes wrong:** Laptop firewall is disabled today (state 0); the phone browser can reach the laptop even if clients are isolated from each other; `localhost` always works.
**How to avoid:** the evidence is an ESP32-originated request line in uvicorn's log with the ESP32's hotspot IP, three cold boots, on the exact phone/SSID/settings of the defense, with the firewall in its defense-day state. Use ASCII SSID, WPA2, iPhone "Maximize Compatibility", Android 2.4 GHz band, hotspot auto-off disabled (PITFALLS 1-3). Keep a second SSID in `networks`.

### Pitfall 5: Python 3.15 default and the AirPlay port
**What goes wrong:** `uv init`/`uv run` without a pin picks 3.15.2; port 5000 is occupied by ControlCenter.
**How to avoid:** `requires-python = ">=3.14,<3.15"` + `.python-version`; always port 8000.

### Pitfall 6: Locking yourself out of the board
**What goes wrong:** A `main.py` that catches `BaseException`, or reboots in a loop before `mpremote` can interrupt, makes the board unreachable without a reflash.
**How to avoid:** the 1.5 s safe window, `except Exception` only, and no `machine.WDT` in this phase (it cannot be stopped once started).

### Pitfall 7: PIR and HC-SR04 mask failures
**What goes wrong:** Unpowered/miswired HC-SR04 -> -2 forever -> treated as "no object" silently; PIR false-triggers from the open front and from supply noise.
**How to avoid:** print `fails` and raw values in the evidence run; PIR shroud, minimum sensitivity, PIR on its own decoupling (PITFALLS 6/7); never let PIR alone be the only demo path (D-12).

### Pitfall 8: LDR self-illumination / wrong direction
**What goes wrong:** The LED raises the LDR reading, releases "dark", and flickers; or the divider is wired the other way so `<` never fires.
**How to avoid:** measure LED-on vs LED-off raw values; `hyst` > delta or shield; confirm direction with covered/uncovered captures before fixing `op`.

### Pitfall 9: Pins 16/17
**What goes wrong:** PITFALLS.md lists them as safe; the MicroPython quickref says they connect flash on some modules.
**How to avoid:** keep them out of `pins.py`.

## Code Examples

### Backend stub (laptop, verified pattern)
```python
# backend/app/main.py
import datetime, os, secrets
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel
app = FastAPI(title="Casa Domotica")

@app.get("/ping")
def ping():
    return {"ok": True, "t": datetime.datetime.now(datetime.UTC).isoformat()}

class Sync(BaseModel):
    device_id: str
    config_version: int

@app.post("/api/device/sync")                     # STUB: Phase 2 replaces the body
def sync(body: Sync, x_device_token: str = Header()):
    if not secrets.compare_digest(x_device_token, os.environ.get("DEVICE_TOKEN", "dev-token")):
        raise HTTPException(401)
    return {"config_version": 0, "server_time": datetime.datetime.now(datetime.UTC).isoformat()}
```
Tag: the prototype with a literal token ran this session; `compare_digest` and env lookup are the only additions.

### On-device test run (same cases as pytest)
```python
# shared/engine_cases.py: plain functions, no pytest import
try:
    import engine
except ImportError:
    from shared import engine        # CPython under pytest
# def test_*(): ... assert ...
```
```python
# tests/test_engine.py
from shared.engine_cases import *    # noqa: pytest collects the test_* functions
```
```bash
uv run pytest -q
uv run mpremote exec "import engine_cases as c; [getattr(c,n)() for n in dir(c) if n.startswith('test_')]; print('engine cases OK')"
```
The prototype cases that passed on CPython: dark + hand turns on then hold then off; not dark -> `auto:idle`; PIR alone triggers; LDR readings oscillating inside the hysteresis band 1000..1300 never toggle; `min_on_s` blocks an early OFF (`auto:dwell`); stale (`None`) readings keep the state; Manual switches immediately both ways; moving-average and median `Filter`. Add a source-portability guard test (no `import`/`dataclass`/`typing`/f-string/`deque` in `shared/engine.py`).

### pytest configuration
```toml
[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
```

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| `esptool.py write_flash` | `esptool write-flash` (v5 hyphenated; underscore forms warn) | Use hyphenated commands in the checklist |
| `uasyncio` import | `import asyncio` (MicroPython 1.29) | Same module name as CPython; helper shares code |
| `urequests`/`requests` blocking | asyncio streams + `wait_for` | Required to keep lights live offline |
| `ADC.read()`/width tricks | `ADC.read_u16()` 0-65535 | Documented, portable across ports |
| OpenSCAD/coupon work in Phase 1 | Dropped (D-01) | ROADMAP + REQUIREMENTS edits required |

**Deprecated/outdated:** `wlan.config('hostname')` (use `network.hostname()`); Starlette's `TestClient` with plain `httpx` (use `httpx2`).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `engine.py` runs unchanged on MicroPython 1.29 (only CPython 3.14.7 was run; the sandbox blocked running the Homebrew MicroPython 1.29.0 binary) | Pattern 1 | Needs small rewrite of a construct; caught by the on-device `engine_cases` run |
| A2 | ESP32 `sys.path` includes `''` and `/lib` | Deploy | `import engine` fails; fallback `:lib/engine.py` |
| A3 | Placeholder numbers (LDR 16000/hyst 4000, HC-SR04 10/4 cm, hold 25 s, min_on 3 s, min_off 1 s) and LDR wired brighter = higher | Config document | Rule never fires or flickers until calibrated; spike capture step fixes it |
| A4 | Classic ESP32 pin map (34, 27, 25, 26, 23); S2/S3/C3 need a different map | Hardware | Re-plan pins after `chip-id` |
| A5 | HC-SR501 warm-up ~60 s and pot behavior (from CONTEXT, not datasheet-checked) | Drivers | PIR false triggers early; HC-SR04 is the primary path anyway |
| A6 | iPhone hotspot subnet `172.20.10.0/28`, client-isolation behavior varies by phone (PITFALLS, MEDIUM/LOW) | Network | Hotspot gate fails; switch phone/travel router per roadmap gate |
| A7 | The listening binary for the macOS firewall is the framework `Python.app`, not the venv symlink | Network | Allow-list edit has no effect; use firewall-off fallback |
| A8 | ESP32 MicroPython floats are single precision | Pattern 1 | Tests too strict on equality; use approx |
| A9 | `fs mkdir` errors on an existing directory in mpremote 1.29 | Deploy | Extra guarded `exec` step |
| A10 | Wi-Fi/ping behavior of `httpmini.py` on the real board (only CPython runs and MicroPython source reads) | Network | Fixed in the spike; it is the spike's purpose |

## Open Questions (RESOLVED)

1. **Which ESP32 variant is on the desk?**
   - Known: no board is attached to the Mac right now (no `/dev/cu.usb*`, only Bluetooth/debug-console).
   - Unclear: chip type, which sets flash offset, ADC1 pins and the firmware file.
   - Recommendation: first HUMAN step is `uv run esptool chip-id`; record the output in `docs/evidence/`; then confirm or rewrite `pins.py`.
   - **RESOLVED (handled at execution, D-07):** Plan 01-04 Task 2 step 1 runs `uv run esptool chip-id` before any GPIO number exists and writes `docs/evidence/chip-id.txt`. Step 2 picks the pins from that result: the classic ESP32 map, or a re-derived map for S2/S3/C3. `firmware/pins.py` records `VARIANT` and the sha256 of `chip-id.txt`, and `tests/test_pins.py` checks both against the file. No plan assumes a variant before then.
2. **Which phone and what client-isolation behavior?**
   - Recommendation: run the cold-boot test on the exact phone; if ESP32->laptop fails, follow the roadmap gate (second hotspot or travel router) before any feature work.
   - **RESOLVED (handled at execution by ROADMAP gate (a)):** Plan 01-04 Task 2 step 6 requires three ESP32 `/ping` 200 lines from the ESP32's own hotspot IP. Plan 01-05 Task 2 step C repeats this with true USB power cycles and adds the phone browser from a third IP. If it fails, gate (a) applies: switch to `networks[1]` (the second hotspot) or a travel router before any Phase 2 work. The device config holds an ordered network list (D-13), so the switch needs no code change.
3. **Does the course PDF mandate a DBMS?** (STACK.md carry-over.) SQLite assumed; the ORM keeps this a one-URL change.
   - **RESOLVED by the user (2026-11-14): yes. The course PDF requires a database server (MySQL or PostgreSQL), and SQLite is not acceptable. The user chose PostgreSQL.** Applied as follows:
     - Plan 01-01 Task 1 is the blocking user gate: `brew install postgresql@18` (18.6), `brew services start postgresql@18`, role `casa`, databases `casa` and `casa_test`, and the two URLs in the git-ignored `.env`. The executor then checks `pg_isready` and `listen_addresses = localhost`.
     - Plan 01-01 Task 2 installs `psycopg[binary]==3.3.9`, which is in the same legitimacy gate.
     - Plan 01-03 builds the models on PostgreSQL: `DATABASE_URL`, no pragmas, `postgresql_where=` on `uq_alert_open`, and sequence `setval` after the seed. The tests run against the real `casa_test` database (`TEST_DATABASE_URL`), never SQLite, and refuse any database whose name does not end in `_test`. The schema is exported with the 18 `pg_dump --schema-only --no-owner`.
     - Plan 01-03 also records DEC-05 and updates STACK.md and PROJECT.md. `.claude/CLAUDE.md` is left stale for the user.
4. **MicroPython unix-port check of the engine.** `brew fetch micropython` downloaded the 1.29.0 bottle; running it from an extracted location was denied by the sandbox. Option for the user: `brew install micropython`, then `micropython -c "import sys; sys.path.insert(0,'shared'); import engine_cases as c; [getattr(c,n)() for n in dir(c) if n.startswith('test_')]"`. The on-device `mpremote exec` run is the fallback.
   - **RESOLVED (superseded by the on-device run):** Plan 01-04 Task 3 runs `uv run python tools/device.py engine-cases`. It executes the same `shared/engine_cases.py` on the real ESP32 under MicroPython 1.29.0 and requires `engine cases OK` with no `Traceback`. That is a stronger check than the unix port and settles A1 and A8. The unix port is not installed or used.
5. **LED transistor part on hand** (BC337/2N2222/MOSFET) and LED color: affects resistor values only.
   - **RESOLVED as a stated assumption (the user supplies the part at execution):** no plan decision depends on which part is on hand. Plan 01-04 Task 2 step 2 writes wiring notes for both options into the `firmware/pins.py` header: an NPN (BC337/2N2222) through a 1 kOhm base resistor, or a logic-level MOSFET with a 100 kOhm gate pull-down. The LEDs get their own resistors from 5 V. The user wires whichever part is on hand in Plan 01-05 Task 2 step A. Plan 01-05 Task 3 checks the result through the light transitions (`gesture.txt`, `flicker-60s.txt`, `pir.txt`).
6. **Delivery date** is still unconfirmed (STATE.md).
   - **RESOLVED as user-supplied, out of Phase 1 scope:** no Phase 1 task depends on the date. The user supplies it, as listed under "The user provides" in PROJECT.md, for the documentation cover page (portada) and for Phase 4 scheduling. It is tracked in STATE.md.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.14 | backend, tests | yes | 3.14.7 (`/opt/homebrew/bin/python3.14`) | none needed; do not use 3.15.2 default |
| uv | project/venv | yes | 0.10.2 | pip + venv |
| sqlite3 CLI | `schema.sql` export (superseded 2026-11-14) | yes | 3.51.0 | not used after the PostgreSQL decision |
| PostgreSQL server | DATA-03 (models, seed, tests, `pg_dump` export) | partly: Homebrew `postgresql@14` 14.18 installed and linked, service not running; `postgresql@18` 18.6 available, not installed | 18.6 (target) | none: installed and started by the user at the Plan 01-01 Task 1 gate; plans call the 18 binaries by full path because the 14 `pg_dump` on PATH cannot dump an 18 server |
| curl | reachability checks | yes | 8.7.1 | - |
| Node 26 | not needed this phase | yes | 26.12.1 | - |
| esptool / mpremote | flashing/deploy | no (not installed) | 5.6.0 / 1.29.0 on PyPI | `uv add --dev` (needs internet once) |
| pytest | tests | no | 9.2.0 on PyPI | `uv add --dev` |
| ESP32 board | spike, breadboard | not attached | unknown variant | **blocking for SC3/SC4 hardware parts** (HUMAN) |
| Phone hotspot | SC3 | unknown | - | second hotspot / travel router |
| macOS firewall | SC3 | Disabled (State = 0) | - | re-test with defense-day setting |
| Port 8000 | backend | free | - | 5000 is AirPlay (ControlCenter) |
| MicroPython unix port | optional engine check | not installed (`brew` formula 1.29.0 available) | - | on-device `mpremote exec` run |

**Missing with no fallback:** the ESP32 board, sensors, transistor/LED parts and phone are human-supplied; hardware steps are `[HUMAN]` gates.
**Missing with fallback:** esptool, mpremote, pytest (install via `uv add --dev`).

## Verification Map (success criteria 3-5)

`.planning/config.json` has `"nyquist_validation": false`, so the full Validation Architecture template is omitted per the agent rules; the map below answers focus area 8.

| SC | Behavior | Type | Command / procedure | Evidence file |
|----|----------|------|---------------------|---------------|
| 3a | Chip identified | HUMAN | `uv run esptool chip-id` | `docs/evidence/chip-id.txt` |
| 3b | Cold boot x3 joins hotspot and reaches `/ping` | HUMAN + log | Backend running on `0.0.0.0:8000`; unplug/replug USB power 3 times; each time expect a line `<esp32-ip>:<port> - "GET /ping HTTP/1.0" 200 OK` in uvicorn's output; also `uv run mpremote fs cat :netlog.txt` (device writes a bounded log) | `docs/evidence/coldboot-ping.log` |
| 3c | Phone browser reaches laptop | HUMAN | open `http://<laptop-ip>:8000/ping` on the hotspot phone | screenshot |
| 3d | Laptop firewall state recorded | auto | `/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate` | log line |
| 3e | Control loop keeps running with `/ping` unreachable | HUMAN + serial | Stop uvicorn; run `mpremote repl`; expect `ping fail ...` lines every ~5 s while the control log keeps `ticks` rising and `max_gap_ms` under about 300; cover the LDR / wave a hand, LED still switches | serial capture + clip |
| 3f | Helper unit behavior | auto | `uv run pytest tests/test_httpmini.py` (spawn uvicorn on a free port or use a local asyncio server; assert 200/401/timeout within budget) | pytest output |
| 4a | Engine rules, hysteresis, dwell, hold, manual, stale | auto | `uv run pytest -q tests/test_engine.py` | pytest output |
| 4b | Engine portable | auto | guard test over `shared/engine.py` source | pytest output |
| 4c | Same cases on the device | HUMAN | `uv run mpremote exec "import engine_cases as c; ..."` prints `engine cases OK` | serial capture |
| 4d | No flicker at threshold on the real LDR | HUMAN | hold the LDR in the hysteresis band for 60 s with the engine logging transitions; expect 0-1 toggles | log + clip |
| 4e | Hand in the room -> LED on, off after `hold_s` | HUMAN | demo gesture from D-12 | clip |
| 5a | Contract written | auto | `test -s docs/contract.md` plus manual review that it includes request, response, config document and semantics | file |
| 5b | Schema contains the 9 tables, partial unique index, FKs enforced | auto | `uv run pytest tests/test_models.py` (create_all on a temp DB; assert table set, `uq_alert_open` rejects a duplicate, FK violation raises) | pytest output |
| 5c | `schema.sql` exported | auto | Superseded 2026-11-14 (PostgreSQL): `uv run python -m backend.app.seed --reset`, then `$(brew --prefix postgresql@18)/bin/pg_dump --schema-only --no-owner --no-privileges` into `docs/schema.sql` (Plan 01-03 Task 1) | `docs/schema.sql` |
| 5d | Seed = Sala + 3 sensors + 1 light + rules | auto | assertion in `tests/test_models.py` | pytest output |

Wave 0 gaps (all new): `pyproject.toml` + pins, `tests/`, `shared/engine_cases.py`, `docs/evidence/`. Task ordering: contract + engine + models are laptop-only and can proceed while the human does 3a-3e; 4c-4e need 3a and `pins.py` confirmed.

## Security Domain

`.planning/config.json`: `"security_enforcement": true`, `"security_asvs_level": 1`, `"security_block_on": "high"`.

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (login is Phase 2); device token yes | `X-Device-Token` checked with `secrets.compare_digest`; DB stores `sha256(token)`, never the token |
| V3 Session Management | no | Phase 2 |
| V4 Access Control | minimal | Only `/ping` and the stub are exposed; no user data |
| V5 Input Validation | yes | pydantic model on the sync stub (422 verified) |
| V6 Cryptography | no hand-rolled crypto | token hash via stdlib `hashlib.sha256`; passwords arrive in Phase 2 with pwdlib |
| V14 Config | yes | `firmware/device_config.json`, `.env`, `*.db` git-ignored; example file committed with `CHANGE-ME` |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Unauthenticated POST to the device endpoint from the hotspot LAN | Spoofing/Tampering | token check, 401 verified |
| Wi-Fi password and token in plaintext on device flash | Information disclosure | Accepted for a closed demo; never committed |
| Backend bound to `0.0.0.0` exposes `/docs` and `/ping` to the hotspot | Information disclosure | Accepted (private hotspot); `/docs` is useful evidence |
| Secrets committed by accident | Information disclosure | `.gitignore` entries created in the same task as the config files |

## Sources

### Primary (HIGH confidence)
- micropython v1.29.0 `extmod/asyncio/stream.py`, `funcs.py`, `core.py`, `__init__.py`; `ports/esp32/modsocket.c`, `network_wlan.c`, `machine_adc.c`, `mpconfigport.h` (fetched with curl and read this session)
- `docs.micropython.org/en/latest/reference/mpremote.html`, `esp32/quickref.html`, `library/machine.html`, `library/machine.ADC.html`, `library/network.WLAN.html` (fetched this session)
- pypi.org JSON API: fastapi, uvicorn, sqlalchemy, pytest, httpx2, esptool, mpremote versions and dates (this session)
- Code run this session on CPython 3.14.7: `httpmini.py` vs uvicorn 0.54.0 / FastAPI 0.162.2; engine prototype (8 pytest cases); SQLAlchemy 2.1.8 models, partial unique index and FK enforcement
- Project files: CONTEXT.md, REQUIREMENTS.md, STATE.md, config.json, ARCHITECTURE.md (config doc, schema, patterns), PITFALLS.md (1-8), SUMMARY.md (conflict resolutions), STACK.md (pins)
- Local probes: `uv python list`, `socketfilterfw --getglobalstate`, `lsof -iTCP:5000/8000`, `ls /dev/cu.*`

### Secondary (MEDIUM confidence)
- PITFALLS.md claims about iPhone/Android hotspot behavior (community sources, not re-verified here)

### Tertiary (LOW confidence)
- Anything tagged `[ASSUMED]` in the Assumptions Log

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, versions confirmed on PyPI and installed/run this session (seam verdicts SUS are heuristic artifacts, one human checkpoint recommended)
- Architecture (engine, contract, schema): HIGH on CPython; MEDIUM on MicroPython until A1 is exercised
- Network/hardware: MEDIUM, source-read but board and phone untested
- Pitfalls: HIGH for the source-verified ones (1, 2, 3, 5), MEDIUM for hardware ones

**Research date:** 2026-11-14
**Valid until:** about 7 days for package versions (FastAPI released a patch the day before); the MicroPython 1.29.0 source facts are stable for the project's lifetime.

---

## ESP8266 Addendum (2026-11-15) — supersedes ESP32-specific guidance

**Researched:** 2026-11-15 | **Scope:** the remaining Phase 1 work (plans 01-04 and 01-05, to be replanned) after the board turned out to be an ESP8266 | **Confidence:** HIGH for port facts read from the MicroPython v1.29.0 source and for the local probes; MEDIUM for memory and timing numbers (no MicroPython has run on the board yet).

Tag legend as above. Upstream source citations are `[VERIFIED: micropython v1.29.0 <path>:<lines>]` = file fetched from `raw.githubusercontent.com/micropython/micropython/v1.29.0/` and read this session. Local probes are `[VERIFIED: local probe]` with the output pasted.

### Superseded statements

Everything above this heading stays as history. These ESP32-specific statements no longer hold (line numbers refer to this file; `CLAUDE.md` = `.claude/CLAUDE.md` Technology Stack):

| # | Statement that no longer holds | Replaced by |
|---|--------------------------------|-------------|
| S1 | L4, L54-55, L77 and all "ESP32" wording: the board is an ESP32 | The board is an ESP8266EX with 4 MB flash (probe below) |
| S2 | L17 (D-03), L66, CLAUDE.md: "LDR on ADC1 pins GPIO 32-39; ADC2 raises while Wi-Fi is on" | One analog input only: `ADC(0)` / pin `A0`. No ADC1/ADC2 split exists |
| S3 | L21 (D-07), L784-788 (Open Q1), A4 L774: "variant unconfirmed, ADC1 follows chip-id" | Resolved: chip type `ESP8266EX`. The chip-id-first order and `pins.py` digest check stay (D-07 is about evidence order) |
| S4 | L105, CLAUDE.md, 01-04 Step 4: image `ESP32_GENERIC-20260824-v1.29.0.bin`, offset `0x1000` | `ESP8266_GENERIC-20260824-v1.29.0.bin`, offset `0x0` |
| S5 | L552-562 pin table (34/27/25/26/23), the AVOID tuple, "16/17 are flash pins" | ESP8266 map and rules in section 3 |
| S6 | L566-604 `Adc` shape: `ADC(Pin(pin), atten=ADC.ATTN_11DB)`; L604 "`read_u16()` on ESP32 is raw << (16 - bits)..." | `ADC(0)` only, no attenuation; `read_u16()` is `value * 65535 / 1024` (section 2) |
| S7 | L352, `docs/contract.md:85`, `shared/sala_config.json` param `"atten": "11db"` | `atten` has no meaning on ESP8266; ignore or drop it |
| S8 | L496-497 `ports/esp32/modsocket.c`, `network_wlan.c`, `reconnects`, mDNS-in-modsocket facts; L653 "`reconnects` retries forever" | ESP8266 uses `extmod/modlwip.c` and `ports/esp8266/network_wlan.c`; there is no `reconnects` option (section 5) |
| S9 | L772 (A2): "sys.path includes `''` and `/lib`" is `[ASSUMED]` | Resolved: `/lib` and `/` are appended at boot, so root-level `engine.py` imports work (section 4) |
| S10 | L380 example `"heap_free":81234` and the implicit "plenty of RAM" | The whole MicroPython heap is 38 KB; steady-state free heap will be in the teens of KB (section 4) |
| S11 | CLAUDE.md: Wokwi "ESP32 DevKit" connection diagram | Wokwi lists no ESP8266 board `[CITED: docs.wokwi.com/getting-started/supported-hardware]`; draw the wiring diagram another way (pin table is mandatory anyway) |
| S12 | `esp32-01` as device id everywhere (example config, seed, tests, contract, 01-04 greps) | Misleading for a graded document; recommend a neutral id such as `esp8266-01` (section 9) |
| S13 | L817 Environment: "ESP32 board not attached" | An ESP8266 board IS attached on `/dev/cu.usbserial-0001` (section 1) |
| S14 | 01-04 truth "ESP32 runs MicroPython (1, 29, 0)" and plan text "ESP32-S2/S3/C3 re-derive" | Same check on the ESP8266; the S2/S3/C3 branch is dead |

**Unchanged and still valid:** single-precision floats (A8, now `[VERIFIED]`), asyncio streams + `wait_for` design, HTTP/1.0 helper, config-as-data, the engine, 2.4 GHz-only radio, IP-literal backend host, D-04/D-05/D-06 wiring intent.

### 1. What the attached board is (local probes, read-only, nothing written to `docs/evidence/`)

`[VERIFIED: local probe]` `ls /dev/cu.*` lists `/dev/cu.usbserial-0001`; `system_profiler SPUSBDataType` prints `/dev/cu.usbserial-0001 0001 10c4:ea60 Silicon Labs CP2102 USB to UART Bridge Controller`. macOS 26 (Darwin 25.5.0) enumerates it without a vendor driver.

`[VERIFIED: local probe]` `.venv/bin/esptool --port /dev/cu.usbserial-0001 chip-id` (esptool v5.6.0):
```
Detecting chip type... ESP8266
Connected to ESP8266 on /dev/cu.usbserial-0001:
Chip type:          ESP8266EX
Features:           Wi-Fi, 160MHz
Crystal frequency:  26MHz
```
followed by `MAC:`, the stub-flasher lines, `Chip ID: 0x<8 hex digits>` and `Hard resetting via RTS pin...`. `[VERIFIED: local probe]` `esptool flash-id` printed `Manufacturer: ef`, `Device: 4016`, `Detected flash size: 4MB`.

Consequences: `VARIANT = "ESP8266EX"` appears verbatim in the real chip-id output, and 01-04's `grep -Eqi 'chip (type|is)'` still matches `Chip type:`. A 4 MB chip means the **standard** `ESP8266_GENERIC` image (2 MiB+) applies. Auto-reset over DTR/RTS works (esptool connected on the first try), so no BOOT-button dance is expected.

`[VERIFIED: local probe]` `mpremote connect /dev/cu.usbserial-0001 exec ...` failed with `could not enter raw repl` while the serial stream showed log lines like `WIF: Connect failed as AP cannot be reached`: the board currently runs **some other firmware** (log style looks like Tasmota `[ASSUMED]`) that holds Wi-Fi credentials in flash. 01-04 must add a gate: tell the user that `erase-flash` wipes it, then proceed. The two probes above reset the board via RTS but wrote no flash.

D-07 order: these probes are research only. The executor must still run `esptool chip-id` as the first automated step of the replanned 01-04 and write `docs/evidence/chip-id.txt` itself.

### 2. Flashing MicroPython 1.29.0 on ESP8266 (question 1)

`[VERIFIED: https://micropython.org/download/ESP8266_GENERIC/ fetched this session]` Latest stable is **v1.29.0 (2026-08-24)**. Files, verbatim: `ESP8266_GENERIC-20260824-v1.29.0.bin` (standard, 2 MiB+ flash), `ESP8266_GENERIC-FLASH_512K-20260824-v1.29.0.bin`, `ESP8266_GENERIC-FLASH_1M-20260824-v1.29.0.bin`, `ESP8266_GENERIC-FLASH_2M_ROMFS-20260824-v1.29.0.bin`. Previews `v1.30.0-preview.*` exist (2026-11-06 newest): do not use.

- **Use the standard file.** The 1M build "removes asyncio and FAT-filesystem support" `[VERIFIED: ports/esp8266/boards/ESP8266_GENERIC/board.md]`; mechanism: `mpconfigvariant_FLASH_1M.mk` has `# Note: Implicitly uses the port manifest.`, while the default `mpconfigvariant.mk` has `FROZEN_MANIFEST ?= $(BOARD_DIR)/manifest_2MiB.py` and `manifest_2MiB.py` has `include("$(MPY_DIR)/extmod/asyncio")`. The 512K build also sets `#define MICROPY_PY_ASYNCIO (0)` (`mpconfigboard.h:41`) and `#define MICROPY_PY_FSTRINGS (0)`. The 4 MB board is safe; a 1 MB ESP-01-class board would not run this firmware at all.
- **Download** `https://micropython.org/resources/firmware/ESP8266_GENERIC-20260824-v1.29.0.bin` `[VERIFIED: local probe]` fetched: 643424 bytes, sha256 `94bfdf94a6c48ac5dfe79203577baad61a58c2525cc39a010b934a6666d4c551` (the plan records its own hash). `esptool image-info` shows header `Flash size: 1MB`, `Flash mode: QIO`, so the flash-size flag is **mandatory**: `[CITED: docs.micropython.org/en/latest/esp8266/tutorial/intro.html]` "The `--flash_size` option in the commands above is mandatory. Omitting it will lead to a corrupted firmware." The same page says `-fm dout` is the most compatible fallback.
- **Commands (esptool 5.6.0, hyphenated).** `[VERIFIED: local probe]` argument parsing of both lines was exercised against a nonexistent port and reached the port-open stage; flags come from `esptool write-flash --help` (`--flash-mode/-fm [keep|qio|qout|dio|dout]`, `--flash-size/-fs [detect|keep|...]`, `--erase-all/-e`):
```bash
uv run esptool --port /dev/cu.usbserial-0001 erase-flash
uv run esptool --port /dev/cu.usbserial-0001 --baud 460800 write-flash --flash-mode dio --flash-size detect 0x0 firmware/bin/ESP8266_GENERIC-20260824-v1.29.0.bin
```
  Offset is `0x0` (MicroPython's Makefile deploy target uses `write_flash --flash_size=$(FLASH_SIZE) --flash_mode=$(FLASH_MODE) 0 $<` `[VERIFIED: ports/esp8266/Makefile:199]`). `dio` is `[ASSUMED]` safe for the Winbond W25Q32-class part (`ef:4016`); fall back to `-fm dout` and `--baud 115200` if the first boot loops. `--chip esp8266` is optional (auto-detect worked). The underscore spellings (`write_flash`, `--flash_size`) still parse in 5.6.0 `[VERIFIED: local probe]`, the micropython.org tutorial still prints them.
- **First boot** formats a filesystem and creates the AP `MicroPython-<mac hex>` with key `micropythoN` `[VERIFIED: ports/esp8266/modules/inisetup.py:6-11]`: `ap_if.config(ssid=ssid, security=network.AUTH_WPA_WPA2_PSK, key=b"micropythoN")`. See section 5 (disable it).
- Boards with more than 4 MB flash need an extra `esp_init_data` write `[CITED: intro.html]`; this board has exactly 4 MB, so not needed.
- `esptool chip-id` keeps working as D-07 evidence, but also record `flash-id` (4 MB) in a separate `docs/evidence/flash-id.txt` so `chip-id.txt` stays "only the esptool chip-id output".

### 3. ADC, pins and drivers (questions 2 and 3)

**ADC** `[VERIFIED: ports/esp8266/machine_adc.c:62-74]`:
```
        case 0:
...
            mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("ADC(%d) doesn't exist"), chn);
...
    return value * 65535 / 1024;
```
and `:32` `// The ADC class doesn't have any constants for this port.` Case 1 is the VDD33 reader (not needed). `ADC(0)` takes exactly one integer argument (`mp_arg_check_num(n_args, n_kw, 1, 1, false)`), so `ADC(Pin(n), atten=...)` raises and `ADC.ATTN_*` do not exist. `read()` returns 0-1024 and `read_u16()` exists, scaled to 0-65535 in steps of about 64 (10-bit converter) `[CITED: docs.micropython.org/en/latest/esp8266/tutorial/adc.html: "between 0 (for 0.0 volts) and 1024 (for 1.0 volts)"]`.

**Input range:** bare module/chip input is 0-1.0 V and "can only tolerate a maximum of 1.0 volts" `[CITED: adc.html]`. NodeMCU/Wemos-class boards put a 220 kOhm / 100 kOhm divider in front of `A0` (about 3.2 V full scale, 320 kOhm load) `[CITED: web search results: NodeMCU DevKit v1.0 schematic R13 220k / R14 100k, Tasmota docs, Random Nerd Tutorials "0 to 3.3V because these boards contain an internal voltage divider"]`. Whether THIS board has the divider is `[ASSUMED]` (CP2102 + 4 MB + 26 MHz suggests a NodeMCU-Amica-style board). **Safe discriminating test (cannot exceed 1 V on either type):** 3V3 - 10 kOhm - node - 3.9 kOhm - GND (node about 0.93 V) into A0, then `ADC(0).read()`: about 290 means divider present, about 940 means bare. Do this before wiring the LDR.

**LDR divider (keeps the ESP32 shape):** with the on-board divider, `3V3 - LDR - node - 10 kOhm - GND`, node to A0, is unchanged and brighter still reads higher; full scale (65535) is about 3.2 V at the node, similar to the ESP32 11 dB range, so the placeholder numbers (threshold 16000, hyst 4000, deadband 500) stay the right order of magnitude `[ASSUMED]`. Without the on-board divider the node must stay at or below 1 V (add a series/divider stage). Keep the node impedance low (10 kOhm class) because the ESP8266 ADC input is not buffered `[ASSUMED]`; keep `oversample: 16` and the moving average because Wi-Fi activity adds noise `[ASSUMED]`.

**One analog input = one analog sensor.** The sensor list (LDR analog, PIR digital, HC-SR04 digital, D-03) uses exactly the single channel, so nothing is lost. A second analog sensor (second LDR, gas, soil) would need an external ADC (I2C ADS1115 would take D1/D2 = GPIO5/4); out of scope. DHT stays possible on any non-16 pin (`dht` is frozen: `require("dht")` in `ports/esp8266/boards/manifest.py`; `MICROPY_PY_MACHINE_DHT_READINTO (1)`).

**Pins** `[CITED: docs.micropython.org/en/latest/esp8266/quickref.html]` "Available pins are: 0, 1, 2, 3, 4, 5, 12, 13, 14, 15, 16, which correspond to the actual GPIO pin numbers of ESP8266 chip." `Pin(n)` takes the GPIO number, never a `Dn` alias. `[CITED: docs.micropython.org/en/latest/esp8266/tutorial/pins.html]` "GPIO16 has no pull-up mode." and "All pins except number 16 can be configured to trigger a hard interrupt"; source: `Pin(16) doesn't support pull` (`machine_pin.c:290`), `pin does not have IRQ capabilities` (`machine_pin.c:397`); `PWM can be enabled on all pins except Pin(16)` `[CITED: quickref]`. `machine.time_pulse_us` exists (`#define MICROPY_PY_MACHINE_PULSE (1)`, `mpconfigport.h:78`; returns -2/-1 on timeout, same contract as the ESP32 driver; the loop is pure polling with no `ets_loop_iter`, fine for the 12 ms cap). `Pin(..., Pin.OUT, value=0)` is supported (`value` keyword in `machine_pin.c` init args). `dht` module is available.

NodeMCU label to GPIO `[CITED: randomnerdtutorials.com/esp8266-pinout-reference-gpios]`: D0=16, D1=5, D2=4, D3=0, D4=2, D5=14, D6=12, D7=13, D8=15, TX=1, RX=3. Boot behaviour from the same page: GPIO0 "boot fails if pulled LOW" (FLASH button), GPIO2 HIGH at boot / "boot fails if pulled LOW" (on-board LED), GPIO15 "Boot fails if pulled HIGH", GPIO16 HIGH at boot, GPIO1/3 are the USB-serial UART (debug output at boot), GPIO4/5 "the most safe". GPIOs 6-11 are the flash bus (9 and 10 appear in `pyb_pin_obj` but belong to the flash interface) `[CITED: general.html "pins used to connect SPI flash are not exposed"]`; never use them.

**Proposed pin map** `[ASSUMED]` until the user confirms the silkscreen (`D1`, `D5`... labels) on the actual board:

| Signal | Board label | GPIO (`Pin(n)`) | Why |
|--------|-------------|-----------------|-----|
| LDR divider node | A0 | `ADC(0)`, config `pin: 0` = ADC channel, not a GPIO | the only analog input |
| PIR HC-SR501 OUT (3.3 V logic) | D7 | 13 | plain input, no boot role; NOT D8 (the PIR output can be HIGH at power-up and GPIO15 must be LOW at boot) |
| HC-SR04 TRIG | D6 | 12 | plain output, no boot role |
| HC-SR04 ECHO via 1 kOhm / 2 kOhm divider | D5 | 14 | plain input; ESP8266 GPIOs are not 5 V tolerant, divider stays mandatory (D-05) |
| Light 1 (Sala), GPIO -> 1 kOhm -> NPN base / logic MOSFET gate with 100 kOhm pull-down | D1 | 5 | "most safe" pin, low at boot, so the light stays off while booting |

Rules for `pins.py`/`test_pins.py`: `ADC_CHANNELS = (0,)` replaces `ADC1`; the LDR is checked against it and excluded from the GPIO-uniqueness check; `AVOID = (0, 1, 2, 3, 6, 7, 8, 9, 10, 11, 15, 16)`; `GPIO_OK = (4, 5, 12, 13, 14)` (the five chosen pins plus D2/GPIO4 spare); optional `DLABEL = {5: "D1", 12: "D6", 13: "D7", 14: "D5"}` for the wiring notes.

**How many LEDs / rooms fit.** Digital capacity after the four fixed signals above: free "clean" GPIO is D2 (GPIO4); usable with care: D8 (GPIO15, output to a transistor base with pull-down is actually the ideal case because it must be LOW at boot), D0 (GPIO16, output only, no PWM, reads HIGH at boot so the driver blinks once unless active-low). Avoid D3 (GPIO0) and D4 (GPIO2) for drivers with pull-downs (boot-mode pins), and TX/RX. So at most about 3 additional light channels (4 lights total), and no second analog sensor. The project is a single room with one light channel (D-06), so there is slack; any future multi-room design is bounded by this and by one LDR for the whole board. PWM dimming is possible on every output except GPIO16 with one shared frequency 1-1000 Hz, duty 0-1023 `[CITED: quickref]`; not needed now. Optional free status LED: the on-board LED on GPIO2 is active-low `[ASSUMED]`.

**Power:** ESP8266 Wi-Fi TX bursts and a 5 V PIR/HC-SR04/LED stage share the USB 5 V; use a decent cable/charger and common ground; brown-outs look like random resets `[ASSUMED]`.

### 4. Memory and code size (question 4)

- Heap: `static char heap[38 * 1024];` `[VERIFIED: ports/esp8266/main.c:49]`. `_boot.py` sets `gc.threshold((gc.mem_free() + gc.mem_alloc()) // 4)` `[VERIFIED: ports/esp8266/modules/_boot.py:3]`, so a collection triggers after roughly a quarter of the heap (about 9 KB) is allocated. Free heap right after boot is about 35 KB `[CITED: forum.micropython.org search result, "about 35 KB at startup" on v1.20.0]`; docs just say RAM is "very modest" `[CITED: esp8266/general.html]`.
- `sys.path` `[VERIFIED: main.c:114-115]`: `mp_obj_list_append(mp_sys_path, MP_OBJ_NEW_QSTR(MP_QSTR__slash_lib));` then `..._slash_);`, so files copied to `:` (root) import. This resolves A2; keep the `:lib/` fallback out of the plan.
- Float: `#define MICROPY_FLOAT_IMPL (MICROPY_FLOAT_IMPL_FLOAT)` `[VERIFIED: mpconfigport.h:109]`: single precision, same as ESP32; A8 confirmed.
- asyncio, `json`, `gc`, `time.ticks_*`, `machine.reset`/`freq`/`WDT`, `network.hostname` all exist in the standard build (asyncio is frozen in flash, so it costs only module-object heap, `[ASSUMED]` 2-4 KB).
- **Compilation is the real danger.** Source modules are parsed on the device into heap. Measured here with the matching compiler (`mpy-cross` 1.29.0.post2, `MicroPython v1.29.0 on 2026-08-29; mpy-cross emitting mpy v6.3`, `.mpy` header `4d 06 00 1f`, no native arch bytes):

| File | Source bytes | `.mpy` bytes |
|------|--------------|--------------|
| `firmware/app.py` | 8123 | 3485 |
| `firmware/drivers.py` | 2396 | 1197 |
| `firmware/httpmini.py` | 1803 | 910 |
| `firmware/net.py` | 1401 | 622 |
| `firmware/main.py` | 477 | 244 |
| `shared/engine.py` | 3386 | 1339 |
| `shared/engine_cases.py` | 10066 | 4442 |

  All seven files compile with the real 1.29.0 compiler: no syntax-level CPython-isms `[VERIFIED: local probe]`. Runtime APIs are covered in section 9. Resident bytecode is roughly the `.mpy` size plus object overhead, so the firmware (about 7.8 KB of `.mpy`) is estimated at 9-12 KB of heap, plus config JSON about 4-5 KB parsed, plus tasks/buffers 3-5 KB, plus asyncio 2-4 KB: about 18-26 KB of 38 KB `[ASSUMED]`. Importing `app.py` from source needs an additional transient parse tree and bytecode buffers on top of the resident code and could `MemoryError` before the loop even starts `[ASSUMED]`; `engine_cases.py` (10 KB source) is the highest risk for the on-device test.
- **Recommendation (prescriptive): precompile, do not freeze.** Compile every module except `main.py` (and `device_config.json`/`sala_config.json`) with `mpy-cross` 1.29.0, copy the `.mpy` files, and never leave a same-named `.py` next to them: the importer tries `.py` first and falls back to `.mpy` `[VERIFIED: py/builtinimport.c:78-92]`. No `-march` flag (bytecode only, arch-independent); `-s <name>` avoids embedding the laptop path (the default embeds `/Users/...`). Freezing needs a custom firmware build with the Xtensa toolchain: not worth the schedule risk.
- `mpy-cross` source of truth: the official route is building `mpy-cross/` from the MicroPython v1.29.0 tag (`make -C mpy-cross`; Xcode CLT, `make`, `clang` are present `[VERIFIED: local probe]`). The PyPI wheel `mpy-cross==1.29.0.post2` (alelec, gitlab.com/alelec/mpy_cross) worked in a scratch venv outside the repo and reports the right version, but the legitimacy seam rates it `SUS` (see audit): gate it with `checkpoint:human-verify`, or build from the official tag.
- **Memory gate for the spike:** print `gc.mem_free()` after `gc.collect()` after each import and after the first successful sync; require at least 10 KB free in steady state and no `MemoryError` over 5 minutes `[ASSUMED threshold, tune with the first measurement]`. Add `gc.collect()` at the end of every sync iteration (today only the failure path does it) to keep the pause short and the heap unfragmented.
- Payload/config sizes: the sync body is about 0.5 KB JSON; `json.dumps(...).encode()` plus the header concat make about three transient copies, fine. The config document is 1375 bytes now; keep the Phase 2 document at or below about 2 KB (parsed form is several times larger) and lower `httpmini` `max_resp` from 4096 to 2048-3072 and the read chunk to 256 so a response never needs a multi-KB contiguous `bytes` `[ASSUMED]`.

### 5. Wi-Fi on ESP8266 (question 5)

- 2.4 GHz only, same as ESP32. WPA3 is the risk: iPhone 12 and later default the hotspot to WPA3 and "Maximize Compatibility" falls back to WPA2/2.4 GHz `[CITED: support.apple.com personal hotspot guide as returned by search]`; one ESP8266 forum thread reports the board only connected after turning Maximize Compatibility on `[CITED: esp8266.com/viewtopic.php?p=95916]`. ESP8266 WPA3 support: `[ASSUMED]` none. Android hotspot: set WPA2-Personal and 2.4 GHz.
- No `reconnects` option: `esp_config` accepts `mac, ssid/essid, hidden, authmode, key/password, channel, hostname/dhcp_hostname, protocol, txpower, pm`, anything else hits `mp_raise_ValueError(MP_ERROR_TEXT("unknown config param"))` `[VERIFIED: ports/esp8266/network_wlan.c:556-624,705]`. The existing code never passes `reconnects`, so nothing breaks; Phase 2 "reconnect" must use `isconnected()` polling plus `connect()` again (the SDK auto-reconnect behaviour is `[ASSUMED]`: SDK default reconnect policy and stored station config, not exposed by MicroPython; the tutorial page is silent on it).
- `wlan.config(pm=network.WLAN.PM_NONE)` is valid: `{ MP_ROM_QSTR(MP_QSTR_PM_NONE), MP_ROM_INT(NONE_SLEEP_T) }`, `PM_PERFORMANCE` = `MODEM_SLEEP_T`, `PM_POWERSAVE` = `LIGHT_SLEEP_T` `[VERIFIED: network_wlan.c:730-732]`; `pm` config handled at `:619-620`. Keep it (modem-sleep is the SDK default `[ASSUMED]`).
- `status()` codes: `STAT_IDLE, STAT_CONNECTING, STAT_WRONG_PASSWORD, STAT_NO_AP_FOUND, STAT_CONNECT_FAIL, STAT_GOT_IP` exist `[VERIFIED: modnetwork_globals.h via fetch]`; `isconnected()` is true only for `STATION_GOT_IP` `[VERIFIED: network_wlan.c:292-303]`. `connect(ssid, key)` positional works (`esp_connect` allowed args). `connect()` calls `wifi_station_set_config` (SDK persists it to flash, so each retry may write flash `[ASSUMED]`): keep retries modest (the current 15 s per network is acceptable for a one-week demo).
- **Disable the AP interface** at the start of `net.connect_known`: `network.WLAN(network.AP_IF).active(False)`. The AP starts active on a fresh install `[CITED: esp8266/tutorial/network_basics.html: "Upon a fresh install the ESP8266 is configured in access point mode"; disable with ap_if.active(False)]` with the public password above (an open door on the demo network) and costs power and heap `[ASSUMED]`. Also set a recognisable DHCP name with `network.hostname("casa-sala")` (default `mpy-esp8266`, `mpconfigport.h:91`) so the hotspot client list identifies the board; this helps the MAQ-04 evidence.
- `wlan.scan()` busy-loops `ets_loop_iter()` until done (`network_wlan.c:263-286`): not a CPU hang, but still blocks the asyncio loop for the scan duration; keep avoiding it in steady state.
- Hotspot pitfalls unchanged from the ESP32 text (client isolation, firewall, DHCP subnet), plus: after flashing, the first boot sometimes needs a real RST/USB re-plug before Wi-Fi works `[ASSUMED]`; the planned true USB power cycles cover this.

### 6. asyncio and sockets on ESP8266 (question 6)

- asyncio is in the standard image only (section 2); `asyncio/__init__.py`, `core.py`, `stream.py`, `funcs.py` are the same `extmod/` sources as on the ESP32, so `sleep_ms`, `gather`, `wait_for`, `open_connection`, `run` behave the same at the Python level.
- The socket layer differs: `extmod/modlwip.c` instead of the ESP-IDF BSD sockets. `[VERIFIED: extmod/modlwip.c:1197-1260]` a non-blocking `connect()` (timeout 0) raises `MP_EINPROGRESS` after starting `tcp_connect`, which is exactly what `open_connection` swallows (`stream.py:99-109`: `except OSError as er: if er.errno != EINPROGRESS: raise er`). `[VERIFIED: modlwip.c:1719]` `{ MP_ROM_QSTR(MP_QSTR___del__), MP_ROM_PTR(&mp_stream_close_obj) }`, so a socket abandoned by a cancelled `wait_for` is closed on garbage collection: the existing `gc.collect()` on the failure path is the right mitigation. `open_connection` still has `socket.getaddrinfo(...)  # TODO this is blocking!` (`stream.py:103`); with an IP literal it does not resolve names `[ASSUMED]`.
- Refused/black-holed behaviour (the 01-04 outage tests) is `[ASSUMED]` equivalent: refused ends in an `OSError` (errno may differ from ESP32, the code catches `Exception`), black-hole ends in `asyncio.TimeoutError` from `wait_for`.
- lwIP on the SDK has a small fixed pool of TCP control blocks `[ASSUMED]`; the current design (one short HTTP/1.0 request at a time, closed every cycle) respects that. Do not add concurrent requests; do not shorten `sync_ms` below about 1000 ms.

### 7. USB-serial and mpremote on macOS 26 (question 7)

`[VERIFIED: local probe]` CP2102 (`10c4:ea60`) works with no driver install; path `/dev/cu.usbserial-0001` (the existing 01-04 glob `/dev/cu.usbserial-*` already matches; CH340 boards would appear as `/dev/cu.wchusbserial*` `[ASSUMED]`). Pass it explicitly (`--port` for esptool, `MPREMOTE_PORT` or `connect` for mpremote) because `/dev/cu.debug-console` and the Bluetooth port also exist. mpremote 1.29.0 clears DTR/RTS on connect to avoid spurious Espressif resets `[VERIFIED: .venv/.../mpremote/transport_serial.py:75-85]`. mpremote `exec` and `fs cp` work over the UART REPL at 115200 baud, so deploys are slower than on ESP32-USB boards; precompiled `.mpy` files halve the bytes `[ASSUMED]`. The USB UART is GPIO1/GPIO3, shared with the REPL: never use them, and `print()` output costs UART time (about 10 ms per 120-character line, negligible).

### 8. Watchdog and blocking calls (question 8)

- Pure-Python loops are safe: the VM calls `ets_loop_iter()` every 10 jumps/returns (`MICROPY_VM_HOOK_COUNT (10)`, `MICROPY_INTERNAL_EVENT_HOOK`) `[VERIFIED: mpconfigport.h:128-147]`, which also services the SDK soft watchdog. A long C call is the only trigger: `time_pulse_us` is capped at 12 ms in `drivers.py`, `time.sleep_us(10)` is trivial. Soft-WDT timeout is about 3 s `[ASSUMED]`.
- `machine.WDT()` exists but the timeout is fixed: `if (timeout_ms != 5000) mp_raise_ValueError(NULL);` and creating it sets `ets_loop_dont_feed_sw_wdt = 1`, so from then on you must call `feed()` yourself `[VERIFIED: machine_wdt.c]`. **Recommendation: do not enable it in Phase 1.** A development session that interrupts the app with Ctrl-C (mpremote `exec`) would reset the board 5 s later. Consider it for the Phase 2 defense build only.
- DNS/connect: IP literal, non-blocking connect, `wait_for` 3 s: none of them can starve the WDT. Deep sleep is not needed (GPIO16 would be its wake pin).
- `machine.freq(160000000)` is allowed (`frequency can only be either 80Mhz or 160MHz`, `modmachine.c:69`); setting it first thing in `main.py` roughly halves GC and JSON pauses `[ASSUMED]`; recommended, one line, measured by `gap_max`.

### 9. Delta list: KEEP / CHANGE / DROP (question 9)

**Existing files**

| File | Verdict | What |
|------|---------|------|
| `firmware/drivers.py` | **CHANGE (breaks at import)** | `drivers.py:7-12` builds `_ATTEN = {"0db": ADC.ATTN_0DB, ...}` at import, and `:19` is `self.a = ADC(Pin(pin), atten=_ATTEN[atten])`; neither exists on ESP8266. Replace by `self.a = ADC(0)`; keep `read_u16()` (same 0-65535 units, config thresholds keep their meaning), keep the oversample loop; accept and ignore `pin`/`atten`. `Digital` and `Hcsr04` stay unchanged (`Pin(..., value=0)`, `time_pulse_us`, `time.sleep_us` all exist). Header comment ESP32 -> ESP8266 |
| `firmware/net.py` | KEEP + small CHANGE | Valid as is (`config(pm=PM_NONE)`, `connect`, `status`, `ifconfig`). Add AP off + `network.hostname(...)`; comment "ESP32" |
| `firmware/app.py` | KEEP + small CHANGE | Structure, `now_ms`, `sleep_ms`, loops, `gc` unchanged. Add `gc.collect()` after each sync iteration; deploy as `.mpy`; header comment. `build()` already raises a clear error when a pin is null: the adc sensor must carry `pin: 0` (not null) |
| `firmware/httpmini.py` | KEEP | Optional: `max_resp` 2048-3072 and `read(256)` for heap |
| `firmware/main.py` | KEEP + optional CHANGE | Boot guard (DEC-06) unchanged; optionally `machine.freq(160000000)` before `import app`. Stays a `.py` |
| `firmware/device_config.example.json` | CHANGE | `device_id` `esp32-01` -> neutral id; rest unchanged |
| `shared/engine.py` | KEEP | Portable, compiles with mpy-cross 1.29.0; nothing ESP-specific |
| `shared/engine_cases.py` | KEEP | Run it on the board from its `.mpy`; line-1 comment mentions ESP32 (cosmetic) |
| `shared/sala_config.json` | CHANGE (values only) | adc sensor `pin: 0` (ADC channel); drop `"atten": "11db"` from the adc params; PIR/HC-SR04/light pins from the table in section 3; thresholds stay until calibration |
| `docs/contract.md` | CHANGE | `pin` semantics (`:76`, `:117`: GPIO, or ADC channel for the `adc` driver), `atten` row (`:85`) says "ignored on ESP8266", `esp32-01` examples (`:167`, `:221` area) |
| `tools/device.py` | CHANGE | `DEPLOY_FILES` become compiled `.mpy` (plus `main.py` and configs as is) and `deploy` must remove stale same-named `.py` on the device; docstring/description "ESP32"; `ENGINE_CASES_CODE` unchanged (imports `engine_cases` from `.mpy`); `mpremote_base` unchanged; `tests/test_device_tool.py` follows |
| `tests/test_firmware_loop.py` | CHANGE | Fake `ADC` (`:288-291` defines `ATTN_*`, accepts `*a, **k`) should model the real contract: one int arg, no constants; assert the driver calls `ADC(0)`. `device_id` literal |
| `backend/app/seed.py:26`, `tests/test_models.py:145` | CHANGE (only if the id is renamed) | `DEVICE_NAME = "esp32-01"` and the assertion; plan the rename as one atomic step |
| `backend/app/models.py` | KEEP | `pin: Mapped[int | None]` holds channel 0 fine |
| `.claude/CLAUDE.md` Technology Stack | stale | ESP32-flavoured; the user leaves it stale on purpose for the DB change, flag again rather than edit |

**01-04 must_have truths**

| Truth | Verdict |
|-------|---------|
| chip-id first, `CHIP_ID_SHA256`, test digest | KEEP; `VARIANT = "ESP8266EX"`; regex `chip (type|is)` still matches; add separate `flash-id.txt` |
| pins.py: chip's ADC1, no strapping/flash/USB pins, unique, config has no null | CHANGE: LDR must be ADC channel 0; GPIOs from `GPIO_OK`, none in `AVOID`; adc `pin: 0` counts as non-null |
| ESP32 runs `(1, 29, 0)` and prints `engine cases OK` | CHANGE wording to ESP8266; precompile first (memory); also print `gc.mem_free()` |
| 3 hard resets -> 3 `GET /ping?dev=esp32-01` 200 from non-loopback IP | KEEP; the `esp32-01` literal in greps follows the id decision |
| `firewall-state.txt` with reachability | KEEP |
| uvicorn stopped 20 s: `max_gap_ms < 300`, `net_fail >= 1` | KEEP; 160 MHz + `gc.collect()` per cycle protect the 300 ms budget |
| blackhole host: failures while `ctl ticks=` rises; one `set-host` restores | KEEP |
| DEC-07 + full suite | KEEP; add a DEC-08 recording the ESP8266 board decision (standard 4 MB image only, single ADC) |
| `.env` keeps DB URLs + `DEVICE_TOKEN` | KEEP |
| Prohibitions (secrets, no loopback as evidence, DEV-01 safety) | KEEP |
| Task 1 bench setup / Task 2 Step 4 flash commands | CHANGE: ports glob already matches; replace the flash block with section 2; add the "foreign firmware will be erased" gate; A2 and A4 close |

**01-05 must_have truths**

| Truth | Verdict |
|-------|---------|
| `calibrate.py` math (`ldr_threshold`, exit 3/4, `apply_ldr`) | KEEP; clamp `hyst` to at least about 4 ADC counts (about 256 in u16 units) because the 10-bit step is 64 `[ASSUMED]` |
| Board part: `read_ldr` with 11 dB `ADC(Pin(LDR))` | CHANGE to `ADC(0).read_u16()`; the HC-SR04 read via `drivers.Hcsr04` is unchanged |
| Calibration evidence, calibrated config deployed | KEEP (deploy compiles first) |
| Gesture (hand + dark, backend stopped), 60 s no-flicker, PIR wave | KEEP; unchanged semantics |
| 3 true USB power cycles + phone ping from a third IP | KEEP; expect 5-10 s to join Wi-Fi after power-up |
| Demo clip with user attestation, pytest on calibrated config | KEEP |
| Wiring text (LDR to a GPIO, ADC1) | CHANGE to labels in section 3 and the A0 divider test |

**Suggested new must_haves for the replan:** (1) the board answers `sys.implementation.version == (1, 29, 0)` and `os.uname().machine` names the ESP8266 `[ASSUMED string]`; (2) the AP interface is inactive after `net.connect_known` (`network.WLAN(network.AP_IF).active()` is `False`); (3) steady-state `gc.mem_free()` is at least 10 KB over 5 minutes with no `MemoryError`; (4) the executor confirmed with the user that the board's existing firmware may be erased before `erase-flash`; (5) the `A0` divider test result is recorded before the LDR is wired.

### ESP8266-specific pitfalls (add to Common Pitfalls)

1. **Import crash from ESP32 API names** (`ADC.ATTN_*`, `ADC(Pin(...))`): fixed by the drivers CHANGE; the laptop fake must model the real API or the test is blind.
2. **MemoryError compiling from source** and `.py` shadowing `.mpy`: precompile, delete stale `.py` on the device.
3. **Strapping pins:** GPIO0 LOW = flash mode, GPIO2 must be HIGH, GPIO15 must be LOW at boot. A PIR OUT on D8, a pull-down on D3/D4, or a driver pulling D8 HIGH stops the boot.
4. **GPIO16** has no pull and no IRQ (`ValueError`/`OSError` from the port), so never use it for the PIR or ECHO.
5. **ADC over-voltage** on a board without the divider: more than 1 V on A0 can damage it; use the safe test first.
6. **Default open door:** the factory AP with a published password stays on unless disabled.
7. **Hotspot security mode:** WPA3 or "Maximize Compatibility" off on iPhone makes the board look "dead".
8. **WDT enabled during development** resets the board 5 s after Ctrl-C.
9. **Pre-existing firmware on the board** makes mpremote fail with `could not enter raw repl` until `erase-flash` and re-flash.

### Package Legitimacy Audit (addendum)

Ran `gsd-tools query package-legitimacy check --ecosystem pypi mpy-cross esptool mpremote`:

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| esptool 5.6.0 | PyPI | published 2026-10-15 (latest) | not reported by seam | github.com/espressif/esptool | SUS (`unknown-downloads`, seam artifact) | Already pinned and installed in `pyproject.toml`/`uv.lock` since Plan 01-01; nothing new |
| mpremote 1.29.0 | PyPI | published 2026-08-24 | not reported | github.com/micropython/micropython | SUS (`unknown-downloads`, seam artifact) | Already pinned and installed; nothing new |
| mpy-cross 1.29.0.post2 | PyPI | published 2026-08-29 | not reported | gitlab.com/alelec/mpy_cross | SUS (`unknown-downloads`) | `[ASSUMED]` name (found by PyPI lookup, not from MicroPython docs). Installed only in a throwaway venv outside the repo; `postinstall` null. **Planner must add `checkpoint:human-verify` before `uv add --dev mpy-cross`**, or build `mpy-cross` from the official v1.29.0 tag instead (no new package) |

**Removed [SLOP]:** none. **Flagged [SUS]:** mpy-cross (above).

### Environment Availability (addendum)

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| ESP8266 board on USB | all hardware steps | yes | ESP8266EX, 4 MB, CP2102, `/dev/cu.usbserial-0001` | none needed |
| esptool | flash, chip-id, flash-id | yes (`.venv`) | 5.6.0 | none needed |
| mpremote | deploy, exec | yes (`.venv`) | 1.29.0 | none needed |
| mpy-cross | precompile `.mpy` | no (not in repo) | 1.29.0.post2 available on PyPI | build from official tag; or deploy `.py` and rely on the memory gate (not advised) |
| Xcode CLT, `make`, `clang` | build mpy-cross from source | yes | `/Library/Developer/CommandLineTools` | PyPI wheel |
| MicroPython on the board | everything | no (foreign firmware present) | none | flash per section 2 |
| Wokwi simulation | wiring diagram | no ESP8266 support | - | hand/Mermaid diagram + pin table |

### Assumptions Log (addendum)

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A11 | The board has the 220 kOhm / 100 kOhm divider on A0 (NodeMCU-Amica style) | 3 | LDR node above 1 V would over-volt A0; the safe divider test settles it before wiring |
| A12 | Silkscreen labels D1/D5/D6/D7 map to GPIO 5/14/12/13 as on NodeMCU | 3 | Wrong GPIO wired; confirm against the board's printed labels or schematic |
| A13 | `-fm dio` works on this flash chip; image header is QIO/1MB | 2 | Boot loop; retry `-fm dout`, 115200 baud |
| A14 | Resident RAM estimate 18-26 KB of 38 KB; source import of `app.py` could fail | 4 | Out of memory; the memory gate and `.mpy` deploy mitigate; could force freezing or trimming `app.py` |
| A15 | `mpy-cross` 1.29.0.post2 output (`.mpy` v6.3, small-int bits 31 default) loads on this port | 4 | `incompatible .mpy`; verify on the first deploy, fall back to `.py` for a module |
| A16 | ADC noise with Wi-Fi active is acceptable with 16x oversample + 8-sample average | 3 | Flicker near threshold; widen `hyst` |
| A17 | SDK auto-reconnect and flash-persisted station config behave as described | 5 | Reconnect policy for Phase 2 differs |
| A18 | ESP8266 lacks WPA3; "Maximize Compatibility" suffices for iPhone | 5 | Hotspot join fails; use a WPA2 phone/router (ROADMAP gate (a)) |
| A19 | lwIP has a small TCP PCB pool; sequential requests are safe | 6 | `ENOMEM` on connect after many failures; `gc.collect()` + longer `sync_ms` |
| A20 | `machine.freq(160000000)` helps pauses and is harmless on USB power | 8 | None material; remove if flaky |
| A21 | Board runs Tasmota-style firmware; erasing it is acceptable | 1 | User wants it back; ask before `erase-flash` |
| A22 | `os.uname().machine` reports an ESP8266 string | 9 | Only the suggested new check; use `sys.implementation` + `sys.platform` (`"esp8266"`, `mpconfigport.h:177`) instead |

### Open Questions (addendum)

1. **Does the board have the A0 divider?** Known: likely yes. Unclear: not measured. Recommendation: do the 0.93 V test first, record the reading in `docs/evidence/`.
   **RESOLVED by plan:** Plan 01-06 Task 1 (`a0_has_divider()` and the tool's step 0, tested) and Task 2 step B (A0 test divider read before the LDR is connected; `a0_raw=` and `a0_divisor=` recorded in `docs/evidence/calibration.txt`, checked by Task 3).
2. **Device id rename (`esp32-01`).** Known: appears in 6 tracked files plus the plan greps. Recommendation: rename once to `esp8266-01` in the replan (seed, tests, contract, example config, greps) because the course documents are graded.
   **RESOLVED by plan:** renamed to the chip-neutral `casa-sala` instead of `esp8266-01` (assumption-delta decision in Plan 01-04): Plan 01-04 Task 3 (example config, seed, model test, firmware harness) and Task 4 (contract, DEC-07); the live `casa` database is reseeded with `seed --reset` and checked by query in Plan 01-05 Task 2.
3. **`mpy-cross` source:** PyPI wheel (SUS gate) or build from the official tag. Recommendation: PyPI wheel behind one `checkpoint:human-verify`, since it already ran correctly here; the official-tag build is the zero-trust fallback.
   **RESOLVED by plan:** Plan 01-04 Task 1 is a blocking `checkpoint:decision` before any compiler exists (c: no compiler, `.py` sources, default and recommended because it keeps the "no compile toolchain" constraint, user direction 2026-11-15; a: official v1.29.0 tag build and b: the PyPI wheel via `uv tool` after the user's package check, both explicit constraint overrides, e.g. if the 01-05 memory gate fails). Task 2 applies the route; Task 4 records route, provenance and the constraint deviation in DEC-07.
4. **Is precompiling enough?** Unknown until `gc.mem_free()` is measured on the board. Recommendation: make the memory gate the first on-device step; if it fails, trim `app.py` diagnostics before considering freezing.
   **RESOLVED by plan:** resolved by the Plan 01-05 Task 3 memory gate (5 minutes, `memgc` >= 10240, no `MemoryError`, recorded in `docs/evidence/board-runs.txt`); fallback: trim `app.py` diagnostics (under compiler route c, first reopen the DEC-07 compiler decision).
5. **Which silkscreen labels does the board show?** Recommendation: user confirms before the executor writes `pins.py`.
   **RESOLVED by plan:** Plan 01-05 Task 1 (the user reads the board name and the A0, D1, D5, D6, D7 labels in the blocking gate) and Task 2 Step 2 (stops if they differ from the NodeMCU mapping before `pins.py` is written).

### Security notes (ASVS L1, addendum)

V14/V2: the factory AP password `micropythoN` must not stay reachable; disable the AP interface at boot (section 5). V9: HTTP/1.0 cleartext plus device token on the hotspot is still accepted for the closed demo (T-04-07 unchanged); no WPA3 means the hotspot must be WPA2-Personal with a strong password. Erasing the board's flash removes the previous firmware's stored Wi-Fi credentials; the new credentials live only in git-ignored `device_config.json`.

### Sources (addendum)

Primary: micropython v1.29.0 raw source: `ports/esp8266/{main.c, mpconfigport.h, machine_adc.c, machine_pin.c, machine_wdt.c, modmachine.c, network_wlan.c, modnetwork_globals.h, Makefile, modules/_boot.py, modules/inisetup.py, boards/manifest.py, boards/ESP8266_GENERIC/*}`, `extmod/{modlwip.c, machine_pulse.c, asyncio/*}`, `py/builtinimport.c`; `micropython.org/download/ESP8266_GENERIC/`; `docs.micropython.org/en/latest/esp8266/{quickref, general, tutorial/intro, tutorial/pins, tutorial/adc, tutorial/network_basics}.html`, `reference/mpyfiles.html` (mpy v6.3 for v1.23.0 and up); local runs of esptool 5.6.0 (`chip-id`, `flash-id`, `image-info`, argument parsing), mpremote 1.29.0, mpy-cross 1.29.0.post2; `ls /dev/cu.*`, `system_profiler SPUSBDataType`.
Secondary (MEDIUM): randomnerdtutorials.com ESP8266 pinout reference (boot behaviour, D-labels, A0 range); web search results for the NodeMCU/D1 mini 220k/100k divider and the forum free-heap figures (about 29-35 KB depending on version); docs.wokwi.com supported hardware.
Tertiary (LOW): everything tagged `[ASSUMED]` above.

### Metadata (addendum)

- Standard stack: HIGH (same versions; image name, offset and commands verified)
- ESP8266 port behaviour (ADC, pins, WLAN, asyncio, sockets): HIGH (source read), MEDIUM where it depends on timing or memory
- Memory/timing numbers and pin map: MEDIUM/LOW until measured on the board and confirmed against the silkscreen

**Research date:** 2026-11-15
**Valid until:** about 7 days for the preview/stable image names; the source facts are stable for the project's lifetime.
