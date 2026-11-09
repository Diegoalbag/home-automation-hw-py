# Architecture Research

**Domain:** Small sensor-driven IoT lighting system (ESP32 + MicroPython firmware, laptop-hosted Python web app, relational DB, browser dashboard)
**Researched:** 2026-11-09
**Confidence:** HIGH for the structural patterns (edge rules + versioned config, polling sync, SSE, driver registry, simulator). LOW-MEDIUM for network discovery specifics (mDNS on MicroPython, phone-hotspot client isolation), which must be tested on the real hotspot early.

---

## Recommended Architecture (one-paragraph version)

The ESP32 is the **autonomous controller**: it owns sensor reading and Auto-mode rule evaluation, and it persists the last configuration to flash. The backend is the **system of record and control plane**: it owns users, configuration, history, and alerts, and it pushes versioned configuration down. Configuration flows down, telemetry flows up, over one simple HTTP "sync" exchange that the ESP32 initiates. The browser gets live updates from the backend over Server-Sent Events (SSE). A **simulator** speaks the exact same sync protocol and reuses the exact same rule-engine module as the firmware, so the whole web app can be built and tested before the hardware or the print exist.

Key principle: **the backend never decides whether a light is on in Auto mode.** It only decides *what the rules are*. That is what makes "ESP32 keeps working if the backend drops" true by construction instead of by a fallback hack.

## Standard Architecture

### System Overview

```
┌───────────────────────────────────────────────────────────────────────┐
│                     BROWSER (laptop screen / phone)                   │
│  Login | Dashboard (live rooms, sensors) | Config | Alerts | Reports   │
└───────────┬───────────────────────────────▲───────────────────────────┘
   HTTP POST/GET (user actions)             │ SSE stream (live updates)
┌───────────▼───────────────────────────────┴───────────────────────────┐
│                  BACKEND (Python, on the laptop, 0.0.0.0:8000)         │
│  ┌────────────┐ ┌─────────────┐ ┌───────────────┐ ┌────────────────┐  │
│  │ Web/UI API │ │ Device API  │ │ Live hub      │ │ Alert engine + │  │
│  │ auth, CRUD │ │ /device/sync│ │ (pub/sub→SSE) │ │ offline watchdog│ │
│  └─────┬──────┘ └──────┬──────┘ └───────▲───────┘ └───────┬────────┘  │
│        └───────┬───────┴────────────────┴─────────────────┘           │
│          ┌─────▼──────────────────┐   ┌────────────────────────────┐  │
│          │ Service layer (rooms,  │   │ Discovery responder (UDP)  │  │
│          │ config, readings, ...) │   │ answers "who is backend?"  │  │
│          └─────┬──────────────────┘   └─────────────▲──────────────┘  │
└────────────────┼────────────────────────────────────┼─────────────────┘
                 │ SQL                                │ UDP broadcast
        ┌────────▼────────┐                           │
        │ SQLite (WAL)    │                           │
        │ users rooms ... │                           │
        └─────────────────┘                           │
                                                      │
        ══════ Wi-Fi: phone hotspot (no internet needed) ══════
              ▲ HTTP POST /api/device/sync (device-initiated, ~1 s)
              │   up: readings, light state, events, applied config version
              │   down: config (when version changed), server time
┌─────────────┴─────────────────────────────────────────────────────────┐
│          ESP32 (MicroPython)   — or — SIMULATOR (CPython)             │
│  ┌───────────┐  ┌────────────────┐  ┌─────────────┐  ┌─────────────┐  │
│  │ Sync task │  │ Rule engine    │  │ Sensor      │  │ Light       │  │
│  │ + discovery│ │ (SHARED module)│  │ drivers/HAL │  │ outputs/HAL │  │
│  └─────┬─────┘  └───────┬────────┘  └──────┬──────┘  └──────▲──────┘  │
│        │       ┌────────▼───────────┐      │                │         │
│        └──────►│ Config store (flash)│◄────┘ readings ──────┘ lights  │
│                │ last-known config   │                                 │
│                └─────────────────────┘                                 │
└───────────────────────────────────────────────────────────────────────┘
        sensors (GPIO/ADC/I2C)                      LEDs per room (GPIO/PWM)
```

### Component Responsibilities

| Component | Responsibility (owns) | Does NOT own | Typical Implementation |
|-----------|----------------------|--------------|------------------------|
| **Firmware: HAL + drivers** | Turning a config entry (`driver`, `pin`, `params`) into a `read() -> float` callable; driving LED pins | Any room/sensor naming, any threshold | `drivers/` registry keyed by driver name (`digital`, `adc`, `dht`, `hcsr04`, ...) plus `hal.py` wrapping `machine.Pin/ADC/PWM` |
| **Firmware: rule engine** | Given latest readings + room config, compute each room's light state (Auto: threshold rules with hysteresis; Manual: `manual_on`) | I/O, networking, persistence | Pure-Python module, no `machine` imports; **shared verbatim with simulator and host unit tests** |
| **Firmware: config store** | Persist last valid config atomically (write temp, rename); load at boot; ship a baked-in safe default | Deciding what config is valid beyond schema/shape checks | `config.json` on flash; write only when version changes |
| **Firmware: sync client** | Periodic + event-driven POST to backend; apply returned config; backend discovery and retry; never blocks the control loop | Control decisions | `asyncio` task using non-blocking streams with `wait_for` timeouts |
| **Backend: Device API** | Authenticate device by token, ingest readings/events, return config delta | UI concerns | One endpoint `POST /api/device/sync` |
| **Backend: Web/UI API** | Registration, login/session, room mode, manual on/off, thresholds, sensor config, alerts ack, reports queries | Talking to the device directly | REST/HTML routes + session cookie |
| **Backend: Config service** | Single source of truth for the device config document; bumps `config_version` on every change; renders the JSON the device consumes | Evaluating rules | Builds document from `rooms`, `sensors`, `rules` tables |
| **Backend: Live hub** | Fan out state changes to connected browsers | Persistence | In-process pub/sub (per-client `asyncio.Queue`) feeding an SSE endpoint |
| **Backend: Alert engine** | Create / dedupe / auto-resolve alerts from readings and from device-offline watchdog; acknowledgement lifecycle | Light control | Runs inside ingest path + one periodic background task |
| **Backend: Discovery responder** | Answer UDP discovery broadcasts with the backend's reachable address and port | Anything else | ~20-line `asyncio` datagram protocol on a fixed UDP port |
| **Database** | System of record, history, reports | Live state fan-out | SQLite in WAL mode (a real relational DB; zero install) |
| **Browser dashboard** | Render live state from SSE, send user actions, show history/reports | Business rules | Server-rendered templates + a little JS, charts via a JS chart lib |
| **Simulator** | Impersonate the ESP32 over the real protocol, with controllable fake sensors | Being used in production | CPython script: shared engine + `FakeHAL` + same sync client logic |

## Where Automation Decisions Live (the central design decision)

**Decision: edge-side rule evaluation with backend-pushed, versioned, persisted configuration.** (HIGH confidence — standard "device shadow / desired-vs-reported state" pattern, used by AWS IoT Shadow, Home Assistant ESPHome automations, etc.)

| Decision | Lives on | Why |
|----------|----------|-----|
| Auto mode: "is light on given sensor values?" | **ESP32** | Requirement: keep working with backend down; also gives lowest latency (reaction in tens of ms, not a network round trip) |
| Manual mode: "what state should this room hold?" | **Config** (`mode=manual`, `manual_on`), applied by ESP32 | Manual is *desired state*, not a one-shot command, so it survives dropped connections and ESP32 reboots |
| What the thresholds/rules are | **Backend DB**, pushed to ESP32 | Editable in app, auditable, versioned |
| Whether to raise an alert | **Backend** | Needs history, dedupe, ack lifecycle, UI; alerts are an app concept (no buzzer) |
| Whether the device is online | **Backend** (watchdog on `last_seen_at`) | Only the backend can observe silence |

**Consequences to design in:**

1. **No separate "command" channel.** A manual toggle is just a config change (`rooms.mode`, `rooms.manual_on`) that bumps `config_version`. The device converges to the latest version at its next sync. This removes command queues, ack tracking, and replay bugs.
2. **Config is a complete document, not a patch.** The device replaces its entire config atomically. No merge logic on a 520 KB-RAM microcontroller.
3. **Versioning handshake.** Device sends `config_version` it currently runs; backend replies with the full config only when `server_version != device_version`. The device echoes the new version on the next sync, which is the "applied" acknowledgement the UI can display ("pendiente de aplicar" vs "aplicado").
4. **Boot without backend.** Boot order: load `config.json` from flash; if missing/corrupt, load baked-in default (all rooms Auto with conservative defaults, or lights off); start control loop **before** touching Wi-Fi. Control loop starts in well under a second; network comes up later.
5. **Hysteresis and debounce in the engine** (threshold on/off gap plus minimum dwell). Without it, a reading hovering at the threshold flickers LEDs during the live defense.
6. **Reported state includes the reason** (`auto-rule`, `manual`, `default`) so the UI and event log can explain *why* a light changed.

### Config document (what the device persists and consumes)

```json
{
  "version": 8,
  "sync_ms": 1000,
  "sensors": [
    {"id": 3, "driver": "adc", "pin": 34, "params": {"atten": "11db"},
     "poll_ms": 200, "smooth": 5, "deadband": 20}
  ],
  "rooms": [
    {"id": 1, "light": {"pin": 25, "pwm": false},
     "mode": "auto", "manual_on": false,
     "combine": "any", "default": "off",
     "rules": [{"sensor_id": 3, "op": "<", "threshold": 1500, "hyst": 100, "then": "on"}]}
  ]
}
```

Notes: sensors are normalized to a **single float per channel** (digital -> 0.0/1.0). A multi-value sensor (e.g., DHT temp + humidity) is modeled as two `sensors` rows (`channel` param) sharing one driver read. Pins live in config (not in firmware code), so the sensor list arriving late changes data, not code.

## Data Flow

### Readings up (sensor -> database -> browser)

```
sensor ─► driver.read() ─► smoothing/deadband ─► engine (immediate, local light update)
                                   │
                                   └─► sync buffer ─► POST /api/device/sync (on change or every ~1 s)
                                                              │
                              backend: authenticate ─► stamp server time (now - age_ms)
                                     ─► update rooms.light_on / sensors.last_value (current state)
                                     ─► store reading (downsampled) ─► alert check
                                     ─► log events (light_changed, device_online)
                                     ─► publish to Live hub ─► SSE ─► browser DOM update
```

- **Light reaction is local and instant**; the dashboard lags by <= ~1 s. Nothing in the visible maqueta response waits on the network.
- **Timestamps are assigned by the backend.** The ESP32 has no RTC and no guaranteed NTP on an offline hotspot. Device sends `age_ms` ("this reading is N ms old") and the backend subtracts from its own clock. Never trust or store device wall-clock time.
- **Downsample storage, not live view.** Live values go to the browser every sync; the DB stores a reading only if it moved more than a deadband or >= N seconds (e.g., 10 s) passed since the last stored one per sensor. Keeps the history table small and charts fast. Light changes and mode changes are *always* stored as events.

### Config and manual commands down (browser -> database -> ESP32)

```
browser: PATCH room mode / manual_on / threshold
   └─► backend validates (server-side range checks) ─► DB write (rooms/rules/sensors)
        ─► config_version += 1 ─► log event(config_changed, user_id)
        ─► Live hub: "config pending" to browsers
ESP32 next sync (<= ~1 s): sends config_version=7
   └─► backend replies {"config_version": 8, "config": {...}}
        └─► device validates shape ─► writes temp file ─► rename ─► swaps engine config
             └─► next sync reports config_version=8 ─► UI shows "applied"
```

Worst-case manual latency is one sync interval (1 s) — acceptable for the demo. Optional upgrade if it feels sluggish: long-poll the sync call (`?wait=15`) so the backend holds the response until the version changes; no protocol change otherwise.

### Live updates to the browser

**Use SSE (one-way server -> browser), not WebSockets.** (HIGH confidence) Updates are one-directional; user actions already go through normal POSTs. SSE auto-reconnects in the browser, needs no extra client library, works through the phone browser, and is trivial to implement with an `asyncio.Queue` per connection. Event types: `state` (sensor values + light states + online flag), `alert`, `config_applied`. On (re)connect the server sends a full snapshot first, so the page never depends on missed events.

### Device -> backend transport: HTTP POST sync (not MQTT, not WebSocket)

| Option | Verdict | Reason |
|--------|---------|--------|
| **HTTP POST sync, device-initiated, ~1 s** | **Use** | No broker to install (project notes: none installed); works behind hotspot NAT; testable with `curl`; the simulator is the same 50 lines; request/response gives free "config piggyback" |
| MQTT | Reject | Extra process (Mosquitto) to install, run, and keep alive on the demo laptop; one more thing to explain and fail |
| WebSocket from ESP32 | Reject | MicroPython WS clients are less proven; reconnect and half-open-connection handling is where bugs live |
| Backend polls/pushes to ESP32 (ESP32 as HTTP server) | Reject | Requires knowing the ESP32's changing IP; same discovery problem reversed |

Sync request/response (tiny, JSON):

```
POST /api/device/sync          Header: X-Device-Token: <secret>
{ "device_id": "esp32-01", "config_version": 7, "uptime_ms": 183000,
  "readings": [{"sensor_id": 3, "value": 412.0, "age_ms": 40}],
  "lights":   [{"room_id": 1, "on": true, "reason": "auto"}],
  "events":   [{"type": "boot", "age_ms": 120000}] }

200 { "server_time": "2026-11-09T21:00:00Z", "config_version": 8, "config": { ... } }
        # "config" omitted when versions match
```

## Network at the Defense: how the ESP32 finds the backend

**Constraint:** laptop and ESP32 both join a phone hotspot; the laptop IP can change between sessions; no internet dependency. (Confidence on the individual mechanisms: LOW-MEDIUM; sourced from forum/community material, not verified on hardware. **Treat as a Day-1 risk to test on the actual phone.**)

**Recommended: layered discovery, cheapest-first, with a manual override. All layers land in one `discover_backend()` function.**

| Tier | Mechanism | Reliability | Notes |
|------|-----------|-------------|-------|
| 0 | **Cached last-good address** in `device_config.json` | High while IP unchanged | Try this first on every boot; fastest path |
| 1 | **UDP broadcast discovery (recommended primary)**: ESP32 sends `DISCOVER` to the subnet broadcast address (derive from `ifconfig()` or use 255.255.255.255) on a fixed port; backend's responder replies with its IP:port; ESP32 stores it (tier 0) | Good on any ordinary L2 network; independent of laptop IP, hostnames, DNS | Pure sockets, no libraries, works the same on hotspot or SoftAP. Re-run after N consecutive sync failures (laptop IP changed mid-session) |
| 2 | **mDNS hostname** (e.g., `casa.local`) | Uncertain; **do not depend on it** | MicroPython's ESP32 port includes an mDNS responder and `getaddrinfo` for `.local` has been reported to work, but forum reports show inconsistent hostnames across versions and AP-mode limitations. macOS (Bonjour) resolves its own name fine, so it is a cheap bonus tier to try only if UDP discovery is blocked. Test on your exact firmware build |
| 3 | **Manual override**: edit `backend_host` in `device_config.json` via `mpremote` and reboot | Always works | The documented fallback; takes 30 s at the defense. Keep a one-line `make set-host IP=...` target |
| X | **Static IP on ESP32** | Fragile; avoid | You cannot reserve an address on a phone hotspot's DHCP and iOS/Android use different subnets, so the static IP can land on the wrong subnet. Only viable if you also control the AP |

**Also required, independent of discovery:**
- Backend must bind to `0.0.0.0`, not `127.0.0.1`, and the **macOS firewall must allow incoming connections for Python** (first run shows a prompt; a missed click silently breaks the device). Allow UDP discovery port as well.
- The ESP32 stores **multiple known Wi-Fi networks** (home/dev Wi-Fi and the phone hotspot) in an ordered list and tries each, so the same firmware boots at home and at the defense.

**Known risk: client isolation.** Some hotspots/APs block device-to-device traffic (community reports say phone hotspots frequently do; confidence LOW because no authoritative source was found and behavior varies by phone, OS version and carrier). If laptop and ESP32 cannot reach each other on the hotspot, discovery tiers 1-3 all fail identically. **Test this in the first working session** (laptop pings/curls a trivial server on the ESP32, or ESP32 hits laptop). Plan B, same code path: run the ESP32 in **SoftAP mode** (or join a cheap travel router) and connect the laptop to it; UDP discovery works unchanged. The demo needs no internet, so the laptop losing its uplink is irrelevant.

## Keeping Firmware and App Sensor-Agnostic

The sensor list is unknown; the architecture must make "a new sensor" a data change wherever possible.

1. **Driver registry (only extension point in firmware).** One contract: `Driver(pin, params).read() -> float | None`. `None` = read failure (engine holds last value, marks the sensor stale; backend raises a "sensor fault" alert). Ship generic drivers first - `digital` (PIR, reed, button, flame/IR modules), `adc` (LDR, soil/gas analog), then add `dht`, `hcsr04`, `i2c` ones only when the real list arrives. Unusual sensors = one new file in `drivers/` plus one registry line.
2. **Pins, rooms, thresholds live in config/DB, not code.** `sensors.driver`, `sensors.pin`, `sensors.params_json`, `rooms.light_pin`.
3. **App treats sensors generically.** A sensor is `{name, kind, unit, room, last_value}`. The dashboard renders a card per sensor from the DB; units/labels come from the `sensors` row. No `if sensor == "ldr"` anywhere in the app.
4. **Rules are generic comparisons** (`sensor_id`, `op`, `threshold`, `hyst`, `then`), combined per room with `any`/`all`. That expresses "dark -> on", "motion -> on", "too hot -> off", "door open -> on" without special cases.
5. **Seed file.** A `seed.yaml/json` (rooms, sensors, rules) populates the DB. When the sensor list lands, editing the seed (or the in-app config screen) is the whole adaptation.
6. **Simulator uses the same registry shape**: `FakeHAL` supplies `ScriptedSensor`/`ManualSensor` drivers under the same driver names, so config written for the simulator runs unmodified on the ESP32.

## Simulator and Test Strategy

**The simulator is a first-class component, not a test hack.** It lets the whole web app (the biggest, most-graded surface) be built and demoed with zero hardware.

- **Same protocol, same engine.** The simulator imports the shared `engine.py` (pure Python, runs on both MicroPython and CPython) and speaks the exact sync endpoint. If the simulator works, the contract works; the firmware only needs to match the contract.
- **Controllable inputs.** Sensors are driven by (a) scripted scenarios (a "day cycle": light level sine, motion bursts), (b) a tiny CLI/keypress or local control page to set values live, and (c) random noise to exercise hysteresis.
- **Outage mode.** A flag to stop syncing for N seconds proves "keeps last rules" on the laptop, before the hardware exists: lights (printed state) keep following sensors, and the dashboard shows "dispositivo sin conexión" + an alert.
- **Demo insurance.** If the ESP32 or Wi-Fi misbehaves at the defense, run the simulator against the same backend. Same UI, same data. Keep this option ready and mention it only if needed.
- **Test layers:**
  1. Engine unit tests on host (`pytest`): thresholds, hysteresis, any/all, manual, stale sensor, default state. Fast; also runs the firmware's real logic.
  2. Backend API tests: sync ingest, config versioning, alert creation/dedupe/ack, auth, SSE snapshot.
  3. End-to-end: simulator + backend + browser (manual or Playwright) for the demo script.
  4. Hardware-in-the-loop later: same protocol checks against the real ESP32 via a `mpremote` session and the dashboard.
- Write the **protocol (JSON shapes above) first** and treat it as the contract all three implementers (backend, firmware, simulator) follow. Changing it later costs three edits.

## Recommended Project Structure

```
home-automation-hw-py/
├── shared/
│   └── engine.py            # pure-Python rule engine; imported by firmware, simulator, tests
├── firmware/                # MicroPython; deployed with mpremote
│   ├── boot.py / main.py    # start control loop first, network second
│   ├── hal.py               # machine.Pin/ADC/PWM wrappers
│   ├── drivers/             # registry: digital.py, adc.py, dht.py, ...
│   ├── config_store.py      # atomic load/save + baked-in default
│   ├── net.py               # multi-SSID Wi-Fi connect, reconnect backoff
│   ├── discovery.py         # cached addr -> UDP broadcast -> mDNS -> manual
│   ├── sync.py              # async HTTP client with timeouts
│   ├── device_config.json   # SSIDs, device id/token, backend_host cache (NOT in git)
│   └── Makefile / deploy.sh # copies firmware/ + shared/engine.py to the board
├── backend/
│   ├── app/
│   │   ├── main.py          # app factory, startup tasks (watchdog, discovery responder)
│   │   ├── db.py            # connection, migrations, seed loader
│   │   ├── models/ or sql/  # schema
│   │   ├── routes_ui.py     # pages + user actions
│   │   ├── routes_device.py # /api/device/sync
│   │   ├── services/        # config.py, readings.py, alerts.py, reports.py, rooms.py
│   │   ├── live.py          # pub/sub + SSE endpoint
│   │   ├── discovery.py     # UDP responder
│   │   └── templates/ static/
│   └── tests/
├── simulator/
│   ├── sim.py               # protocol client + FakeHAL + scenarios
│   └── scenarios/
├── seed/                    # rooms.yaml / sensors.yaml / rules.yaml
├── cad/                     # OpenSCAD source + STL (independent track)
└── docs/                    # Spanish documentation, diagrams, evidence
```

### Structure Rationale

- **`shared/engine.py` is the single most valuable file.** It is the automation logic. One copy, three consumers (ESP32, simulator, tests): the thing that is tested is the thing that runs on the board. The deploy script copies it into the board's filesystem; do not fork it.
- **`firmware/` is flat and small.** MicroPython has limited RAM and slow import; fewer, smaller modules. No third-party dependencies if avoidable.
- **`backend/services/` isolates logic from routes**, so the device API, the UI, and the simulator tests call the same functions.
- **`cad/` and `docs/` are separate tracks** with no code dependency, which is what enables the parallel schedule below.

## Architectural Patterns

### Pattern 1: Desired-state / reported-state reconciliation
**What:** Backend holds *desired* config; device reports *applied* version and *actual* light state. UI shows the difference.
**When to use:** Always here: it is the offline-tolerance mechanism and removes the command queue.
**Trade-offs:** Up to one sync interval of apply latency; requires a version counter. Far simpler than reliable command delivery.

### Pattern 2: Control loop independent of connectivity
**What:** Sensor poll -> engine -> output runs in its own `asyncio` task (or loop tick), never awaiting network. Sync is a separate task with hard timeouts.
**When to use:** Always on the firmware.
**Trade-offs:** Slightly more code than a single sequential script; prevents the classic bug where a blocking HTTP call stalls the lights.

```python
# firmware/main.py (shape, not final code)
async def control_loop(state):
    while True:
        for s in state.sensors: state.values[s.id] = s.read() or state.values.get(s.id)
        for room in state.cfg["rooms"]:
            on, reason = engine.evaluate(room, state.values, state.mem)   # shared module
            state.lights[room["id"]].set(on)
        await asyncio.sleep_ms(100)

async def sync_loop(state):
    while True:
        try:
            resp = await asyncio.wait_for(post_sync(state), 3)  # hard timeout
            state.apply_if_new(resp)
        except Exception:
            state.fail_count += 1            # control_loop is unaffected
            if state.fail_count >= 5: await discover_backend(state)
        await asyncio.sleep_ms(state.cfg["sync_ms"])
```

### Pattern 3: Snapshot-then-stream for the dashboard
**What:** SSE connection opens with a full-state snapshot event, then deltas.
**When to use:** The live view.
**Trade-offs:** Tiny extra payload; browser can reload, sleep, or reconnect without desync.

### Pattern 4: Alert lifecycle with dedupe
**What:** `open -> acknowledged -> resolved`. One open alert per `(type, sensor_id/room_id)`; auto-resolve when the condition clears; acknowledgement is a user action.
**When to use:** Alert generation on reading ingest, plus the offline watchdog task (no sync for > 3x sync interval -> "dispositivo sin conexión").
**Trade-offs:** Needs a uniqueness rule; prevents alert floods that make the demo list unreadable.

### Pattern 5: Config-as-data with seed
**What:** Everything room/sensor-specific is rows in the DB, loaded from a seed file.
**When to use:** Sensor-agnostic requirement.

## Minimal Relational Schema

SQLite-flavored DDL (translates 1:1 to PostgreSQL/MySQL if the course requires a server DB; **confirm in the assignment PDF whether a specific DBMS is mandated**).

```sql
CREATE TABLE users (
  id            INTEGER PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  email         TEXT UNIQUE,
  password_hash TEXT NOT NULL,                -- never plaintext; use a vetted hasher
  role          TEXT NOT NULL DEFAULT 'user', -- 'admin' | 'user'
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE devices (
  id              INTEGER PRIMARY KEY,
  name            TEXT NOT NULL UNIQUE,       -- 'esp32-01' or 'simulator'
  token_hash      TEXT NOT NULL,              -- device shared secret
  last_seen_at    TEXT,
  online          INTEGER NOT NULL DEFAULT 0, -- maintained by watchdog
  applied_version INTEGER NOT NULL DEFAULT 0  -- last config_version the device reported
);

CREATE TABLE rooms (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL UNIQUE,
  device_id  INTEGER NOT NULL REFERENCES devices(id),
  light_pin  INTEGER NOT NULL,
  light_pwm  INTEGER NOT NULL DEFAULT 0,
  mode       TEXT NOT NULL DEFAULT 'auto' CHECK (mode IN ('auto','manual')),
  manual_on  INTEGER NOT NULL DEFAULT 0,
  combine    TEXT NOT NULL DEFAULT 'any' CHECK (combine IN ('any','all')),
  default_on INTEGER NOT NULL DEFAULT 0,
  light_on   INTEGER,                         -- last REPORTED state (cache)
  light_reason TEXT,                          -- 'auto' | 'manual' | 'default'
  light_at   TEXT
);

CREATE TABLE sensors (
  id          INTEGER PRIMARY KEY,
  room_id     INTEGER REFERENCES rooms(id),   -- nullable: house-level sensor
  device_id   INTEGER NOT NULL REFERENCES devices(id),
  name        TEXT NOT NULL,
  driver      TEXT NOT NULL,                  -- registry key: 'adc','digital','dht',...
  pin         INTEGER,
  params_json TEXT NOT NULL DEFAULT '{}',     -- driver params (channel, atten, ...)
  unit        TEXT,
  poll_ms     INTEGER NOT NULL DEFAULT 200,
  deadband    REAL NOT NULL DEFAULT 0,        -- storage/send deadband
  enabled     INTEGER NOT NULL DEFAULT 1,
  alert_min   REAL,                           -- alert thresholds (separate from light rules)
  alert_max   REAL,
  last_value  REAL,                           -- cache for fast dashboard
  last_at     TEXT
);

-- "Configuración / parametrización": the editable light rules
CREATE TABLE rules (
  id         INTEGER PRIMARY KEY,
  room_id    INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
  sensor_id  INTEGER NOT NULL REFERENCES sensors(id) ON DELETE CASCADE,
  op         TEXT NOT NULL CHECK (op IN ('<','<=','>','>=','==')),
  threshold  REAL NOT NULL,
  hysteresis REAL NOT NULL DEFAULT 0,
  then_on    INTEGER NOT NULL DEFAULT 1,      -- light state when condition true
  enabled    INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE settings (                       -- key/value: config_version, sync_ms, ...
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE readings (
  id        INTEGER PRIMARY KEY,
  sensor_id INTEGER NOT NULL REFERENCES sensors(id) ON DELETE CASCADE,
  value     REAL NOT NULL,
  ts        TEXT NOT NULL                     -- backend-assigned, ISO-8601 UTC
);
CREATE INDEX idx_readings_sensor_ts ON readings(sensor_id, ts);

CREATE TABLE events (                         -- audit/history of what happened
  id        INTEGER PRIMARY KEY,
  ts        TEXT NOT NULL DEFAULT (datetime('now')),
  type      TEXT NOT NULL,                    -- light_changed, mode_changed, config_changed,
                                              -- device_online, device_offline, login, boot
  room_id   INTEGER REFERENCES rooms(id),
  sensor_id INTEGER REFERENCES sensors(id),
  user_id   INTEGER REFERENCES users(id),     -- null when originated by device/system
  payload_json TEXT
);
CREATE INDEX idx_events_ts ON events(ts);

CREATE TABLE alerts (
  id          INTEGER PRIMARY KEY,
  ts          TEXT NOT NULL DEFAULT (datetime('now')),
  type        TEXT NOT NULL,                  -- threshold_high, threshold_low, sensor_fault, device_offline
  severity    TEXT NOT NULL DEFAULT 'warning' CHECK (severity IN ('info','warning','critical')),
  room_id     INTEGER REFERENCES rooms(id),
  sensor_id   INTEGER REFERENCES sensors(id),
  message     TEXT NOT NULL,
  value       REAL,
  status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','resolved')),
  acknowledged_by INTEGER REFERENCES users(id),
  acknowledged_at TEXT,
  resolved_at TEXT
);
-- one open alert per (type, sensor/room): dedupe at the DB level
CREATE UNIQUE INDEX uq_alert_open ON alerts(type, COALESCE(sensor_id,0), COALESCE(room_id,0))
  WHERE status IN ('open','acknowledged');
```

Relationships: `devices 1-N rooms`, `devices 1-N sensors`, `rooms 1-N sensors` (optional), `rooms 1-N rules`, `sensors 1-N rules/readings/alerts`, `users 1-N events/alerts(ack)`. `settings.config_version` is incremented in the same transaction as any change to `rooms`, `sensors`, or `rules` (do it in one service function so it cannot be forgotten).

Design notes: `rooms.light_on`/`sensors.last_value` are *caches of reported state* so the dashboard needs no aggregate queries; `readings` is the append-only history for charts/reports; `events` gives the "registro de datos/historial" evidence and audit trail for the documentation; alert thresholds (`alert_min/max`) are deliberately separate from light `rules` so a lamp threshold and a warning threshold can differ. Retention: a small cleanup of `readings` older than N days is optional at this scale.

## Build Order and Parallel Tracks

**Constraint:** under one week, solo, print time is the bottleneck. Start the print first; everything else proceeds against the simulator and a breadboard.

### Dependency graph

```
CAD model ──► PRINT (long, passive wait) ───────────────────────────────┐
                                                                         ▼
Protocol + schema + config document (contract) ─┬─► Backend ─► Dashboard ─► Alerts/Reports ──┐
                                                 ├─► Simulator (needs only the contract) ────┤
                                                 └─► Shared engine ─► Firmware ─► Breadboard ─┼─► Integration on hotspot ─► Maqueta assembly + calibration ─► Rehearsal
Docs (continuous, from the artifacts above) ─────────────────────────────────────────────────┘
```

### Suggested phase structure for the roadmap

| # | Phase | Contains | Can run in parallel with | Blocked by |
|---|-------|----------|--------------------------|------------|
| 1 | **Print-critical CAD + contract** | OpenSCAD house (generic LED/sensor mounts, cable routing, short print time) -> STL -> **start printing immediately**; in the same session write the protocol, config document, schema, repo skeleton | (this is the head of the chain) | Nothing |
| 2 | **Backend core + simulator** | DB + seed, auth, device sync endpoint, config versioning, simulator speaking the protocol, shared engine with unit tests | Print running; firmware (3) | Contract |
| 3 | **Firmware on breadboard** | HAL + generic drivers, config store, control loop, sync client, discovery, offline test (kill backend, lights keep following) | Backend/dashboard (2, 4); print | Contract + shared engine (small dependency on 2) |
| 4 | **Dashboard + config UI** | Live view (SSE), per-room Auto/Manual, threshold + sensor editing, "applied" status | Firmware (3); print | Backend core |
| 5 | **Alerts, history, reports** | Alert engine + watchdog + ack UI, readings/events views, charts, report export | Firmware (3); print; docs | Backend core + data flowing (simulator is enough) |
| 6 | **Hotspot integration** | Real ESP32 <-> laptop on the actual phone hotspot, test client isolation + discovery + macOS firewall, outage test | Print finishing | Phases 2-4 |
| 7 | **Maqueta assembly + calibration** | Install LEDs/sensors in the print, set real thresholds, update seed to the final sensor list, record evidence | Docs | Print done + phase 6 |
| 8 | **Docs, slides, evidence, rehearsal** | Continuous from day 1; final polish + defense script (include offline test and simulator fallback) | Everything | Real screenshots/data from 5-7 |

**Ordering rationale:**
- The contract (protocol + schema + config document) is the only real serial dependency before three things can be built independently: backend, simulator, firmware. Spend the first hours on it.
- Printing is a passive wait; the only prerequisite is a printable model. Do not gate it on the sensor list: design mount features parametrically and generically, refine in a second, short print only if needed.
- The riskiest *unknown* is not code but the **network on the hotspot** (isolation, discovery, firewall). Schedule a real hotspot test (phase 6) by mid-week, not on defense day, even with a breadboard.
- Dashboard before reports: a live, controllable demo (the Core Value) is more valuable than complete reporting; reports reuse the same stored data.

### What a solo dev can do while the print runs

CAD/print start -> backend + DB + simulator -> dashboard -> alerts/reports -> firmware on breadboard -> hotspot rehearsal -> docs drafted from real artifacts (diagrams from this file, schema from the DDL, test evidence from simulator + breadboard runs). Everything except final assembly and calibration is independent of the print.

## Anti-Patterns to Avoid

### Anti-Pattern 1: Backend computes Auto lights and sends ON/OFF
**What:** Browser/backend decides light state from latest reading and pushes commands.
**Why bad:** Violates the offline requirement; adds a network round trip to every reaction; lights freeze when Wi-Fi hiccups mid-defense.
**Instead:** Push rules, evaluate on the ESP32.

### Anti-Pattern 2: Blocking network calls in the control loop
**What:** `urequests.post(...)` inside the same loop that reads sensors and sets LEDs, with no or long timeouts.
**Why bad:** A dead backend/IP stalls the lights for the connect timeout - exactly the failure the requirement forbids, and it looks like the offline feature is broken.
**Instead:** Separate `asyncio` tasks, `wait_for` hard timeouts, short (<= 3 s) sync deadline.

### Anti-Pattern 3: Manual toggles as one-shot commands
**What:** "turn on kitchen" sent as a transient command with a queue/ack.
**Why bad:** Lost if the device is offline or reboots; complex retry/ordering logic.
**Instead:** Manual is desired state in config; version-based reconciliation.

### Anti-Pattern 4: Hardcoding sensors, pins, or room names in firmware or app
**Why bad:** The sensor list is pending; late changes become code edits in three places.
**Instead:** Driver registry + config/DB + seed file.

### Anti-Pattern 5: Trusting device timestamps / storing every reading
**Why bad:** No RTC -> 1970 timestamps; 5 readings/s x N sensors floods SQLite and makes charts slow.
**Instead:** Backend stamps time using `age_ms`; downsample stored readings, keep full-rate data live-only.

### Anti-Pattern 6: Hardcoding the laptop IP (or relying solely on mDNS)
**Why bad:** Hotspot DHCP changes IPs; mDNS support on MicroPython builds is inconsistent.
**Instead:** Layered discovery with cached address and a one-command manual override.

### Anti-Pattern 7: Different rule logic in simulator and firmware
**Why bad:** Simulator passes, hardware behaves differently; defeats the purpose of the simulator.
**Instead:** Shared pure-Python `engine.py`.

### Anti-Pattern 8: Secrets (Wi-Fi password, device token) committed or baked into shared code
**Instead:** `device_config.json` in `.gitignore`; provide `device_config.example.json`.

## Scalability Considerations

This is a one-device, single-laptop demo; scale is not a design driver. Included for the documentation's "limitaciones/recomendaciones" sections.

| Concern | This project (1 device, ~10 sensors) | 10 devices | Production |
|---------|--------------------------------------|------------|------------|
| Transport | HTTP sync every 1 s | Same; add long-poll | MQTT broker with TLS |
| Storage | SQLite (WAL), downsampled readings | SQLite still OK; add retention job | PostgreSQL/Timescale |
| Live updates | In-process pub/sub + SSE | Same | Redis/NATS fan-out |
| Auth | Session cookie + device token | Per-device tokens already in schema | Device certs, OAuth |
| Deployment | Laptop on hotspot | Small server on LAN | Cloud (documented as recommendation) |

## Integration Points

### External / Boundary Interfaces

| Boundary | Protocol | Notes |
|----------|----------|-------|
| Browser <-> Backend | HTTP + SSE | Session cookie auth; server-side validation of all ranges (thresholds, pins) |
| ESP32/Simulator <-> Backend | HTTP JSON over Wi-Fi, device-initiated | `X-Device-Token`; full config document down, deltas up |
| ESP32 -> Backend discovery | UDP broadcast + unicast reply | Fixed port; same on hotspot or SoftAP |
| Backend <-> DB | SQL | Single writer is fine at this scale; WAL mode |
| Firmware <-> sensors/LEDs | GPIO / ADC / I2C / PWM | Only via `hal.py` and `drivers/` |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| Routes <-> services | Direct function calls | Routes stay thin so tests and the device API reuse logic |
| Ingest -> alerts / live hub | In-process calls | Same transaction as reading write where practical |
| Config service -> device API | Function: `build_device_config()` | The only place the device JSON is produced |

## Risks Flagged for Phase-Level Research

| Phase | Risk | Why |
|-------|------|-----|
| Hotspot integration (6) | Client isolation; mDNS; macOS firewall | Hardware/OS-specific, cannot be settled from desk research |
| Firmware (3) | Async HTTP client on MicroPython (timeouts, memory), ADC noise on ESP32 (ADC2 unusable while Wi-Fi is on; use ADC1 pins), brownout when many LEDs are driven from 3.3 V pins | Verify on the actual board/firmware version; LEDs beyond a few need a transistor/driver or external supply |
| Assembly (7) | Real sensor list may need drivers beyond the generic ones | Keep the registry; budget half a day |
| Whole project | Assignment PDF may mandate a specific DBMS or UI language/reports format | Check `Proyecto Integrador.pdf` before fixing the DB engine |

## Sources

- Project context: `/Users/diegoalba/Documents/home-automation-hw-py/.planning/PROJECT.md` (constraints, requirements) - HIGH
- Desired/reported state pattern, edge rule evaluation, SSE vs WebSocket, driver-registry and simulator patterns: established IoT architecture practice and author's engineering judgment - HIGH (design reasoning, not a single citable source)
- MicroPython ESP32 mDNS behavior: MicroPython forum threads and PR discussion (https://forum.micropython.org/viewtopic.php?p=60415, https://forum.micropython.org/viewtopic.php?p=47841, https://community.hiveeyes.org/t/esp32-network-discovery-through-mdns-with-micropython/2253) - LOW; old (2019-2021) and conflicting, verify against current firmware docs (docs.micropython.org ESP32 quickref)
- Hotspot client isolation: general community/vendor discussion (https://community.roku.com/t5/Roku-mobile-app/Phone-as-hotspot-other-phone-using-app-can-t-see-Roku/m-p/978812, https://multitech.com/?p=9736) - LOW; not specific to iOS/Android hotspots, must be tested on the actual phone
- ESP32 ADC2/Wi-Fi conflict, brownout, `asyncio.wait_for` on MicroPython: author's prior knowledge of ESP32/MicroPython - MEDIUM; confirm on the target firmware version
