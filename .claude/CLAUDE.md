<!-- GSD:project-start source:PROJECT.md -->

## Project

**Casa Domótica — Proyecto Integrador**

A 3D-printed scale house (maqueta) whose room lights react to sensors in real time, controlled by an ESP32 running MicroPython. A Python web app lets a logged-in user set each room to Auto (editable sensor thresholds) or Manual (switch from the app), watch live status, and consult history, alerts and reports stored in a database. It is a solo university homework project: the "Proyecto Integrador" for Ingeniería en Sistemas, graded on the maqueta, the app, the database, formal documentation and a live defense.

**Core Value:** In the live defense, a sensor change on the maqueta visibly changes the lights and appears in the app, and a setting changed in the app changes how the house behaves.

### Constraints

- **Timeline**: Final delivery in under one week — favors the leanest path that fully meets the assignment
- **Team**: Solo developer — one person builds, assembles, documents and defends
- **Fabrication**: 3D print time is the bottleneck — the house model comes first and is designed for short print time, while firmware and app are built on a breadboard in parallel
- **Tech stack**: ESP32 with MicroPython firmware; Python backend serving a browser dashboard — one language across the project, no compile toolchain
- **Demo environment**: Backend and database run on the user's laptop, ESP32 connects through a phone hotspot — the defense cannot depend on classroom Wi-Fi or internet
- **Language**: Formal documentation and presentation in Spanish; the app UI is also in Spanish to match the audience
- **Assignment**: Must cover every required deliverable in the course PDF — this is what gets graded

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Headline Decisions

## Recommended Stack

### Firmware (ESP32)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| MicroPython | **v1.29.0** (2026-08-24), file `ESP32_GENERIC-20260824-v1.29.0.bin` | Firmware on the ESP32 | Current stable per micropython.org; ESP-IDF 5.5.2 base; previous stable was 1.28.0. Do NOT use the `v1.30.0-preview` nightlies (not stable). | HIGH |
| esptool | **5.6.0** | Erase and flash the MicroPython image | Official flashing tool, installs from PyPI on 3.14. v5 uses hyphenated commands (`write-flash`, `erase-flash`); the underscore forms still work but print a deprecation warning. micropython.org's page still shows the old `esptool.py write_flash` spelling. | HIGH |
| mpremote | **1.29.0** | Copy files, run scripts, REPL, install packages | Official tool shipped with MicroPython, same version number as the firmware. Replaces ampy, rshell and the web REPL. | HIGH |
| `asyncio` (built in) | MicroPython 1.29 | Concurrent sensor reading, rule evaluation and networking | Built into the firmware; no install. | HIGH |
| `aiohttp` client (micropython-lib) | via `mip`, unpinned (no version in source) | Async HTTP POST from the ESP32 | Only the client is implemented. It supports `post(url, json=..., headers=...)`, but has **no timeout parameter** and speaks HTTP/1.0 with `Connection: close`. Always wrap calls in `asyncio.wait_for(..., 3)`. | MEDIUM (read from source, not run on hardware) |
| Sensor | Built-in approach | Notes |
|--------|-------------------|-------|
| DHT11 / DHT22 | `import dht` | Software implementation, works on any pin. Call `measure()` then read; minimum ~2 s between reads for DHT22. |
| LDR (analog) | `machine.ADC` | Use **ADC1 pins (GPIO 32-39)**. ADC2 pins (0, 2, 4, 12-15, 25-27) raise an exception while Wi-Fi is active. Use `ATTN_11DB` for a 3.3 V range. |
| PIR | `machine.Pin(n, Pin.IN)` | Digital input; add software hold time and debounce. |
| HC-SR04 ultrasonic | `machine.time_pulse_us` | About 15 lines; write it directly in `firmware/drivers/`. No package needed. |
| LED per room | `machine.Pin` OUT, or `machine.PWM` for dimming | PWM is on any output pin. Keep each LED behind a resistor on a separate GPIO. |
| I2C parts (BH1750, BME280, ...) | Single-file driver copied into `firmware/lib/` | Only if the sensor list requires it. Prefer vendoring one file over `mip` chains. |

# state = {"readings": {}, "lights": {}, "cfg": cfg, "cfg_ver": 0, "pending_cmds": []}

- Never call blocking `requests` inside the asyncio loop. A dead backend would freeze the lights for the whole timeout, which breaks the "keeps applying last-known rules offline" requirement.
- Persist the received config to flash only when `cfg_ver` changes (avoids flash wear and slow writes in the hot loop).
- `main.py` should catch everything at top level and `machine.reset()` after a delay so a crash does not leave the maqueta dead during the defense.
- Wi-Fi: MicroPython retries a lost connection forever by default (`wlan.config(reconnects=...)`), so the reconnect task mostly just reports status.

### Transport: ESP32 to backend

- Request (device to server): `{device_id, cfg_ver, readings: {...}, lights: {...}, ack_cmds: [...]}` with header `X-Device-Key: <shared secret>`.
- Response (server to device): `{cfg_ver, cfg: {...} | null, cmds: [...]}`. `cfg` is included only when the device's `cfg_ver` is stale; `cmds` carries pending manual on/off commands.

| Criterion | HTTP poll (recommended) | MQTT | WebSocket from ESP32 |
|-----------|------------------------|------|----------------------|
| Moving parts | None beyond the backend | Adds a broker process (Mosquitto or amqtt) | None, but reconnect logic on both ends |
| Install on Mac | `pip` only | `brew install mosquitto` plus config; Mosquitto 2.x defaults to localhost-only, so the ESP32 is refused until a listener and auth are configured (a classic demo-day failure) | `aiohttp` `ws_connect` exists in micropython-lib, less field-tested |
| Command latency | up to 1 s (poll interval) | ~instant | ~instant |
| Works through phone hotspot/NAT | Yes, outbound only | Yes | Yes |
| Offline behavior | Trivial: request fails, rules keep running | Needs client reconnect handling | Needs reconnect handling |
| Debuggable | `curl` and browser | Needs MQTT client tools | Needs ws tooling |
| Fits "last-known rules offline" | Natural | Natural | Natural |

### Backend (Python 3.14)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| Python | 3.14.7 (installed) | Runtime | Everything below declares 3.14 support and imported cleanly in a 3.14.7 venv. | HIGH |
| uv | installed | Project/venv/lockfile manager | Already on the Mac; `uv init`, `uv add`, `uv run`, and a lockfile reproduces the demo environment. | HIGH |
| FastAPI | **0.162.2** (2026-11-07) | HTTP API + HTML pages + SSE endpoint | Async, typed, auto OpenAPI docs at `/docs` (useful evidence for documentation), serves both the device API and the dashboard. 3.14 classifier present. | HIGH |
| Starlette | 1.10.0 (pulled by FastAPI) | ASGI core, `SessionMiddleware` | Starlette is now 1.x; `SessionMiddleware` import verified. | HIGH |
| Uvicorn | **0.54.0** (`uvicorn[standard]`) | ASGI server | Standard FastAPI server; `--reload` for dev. | HIGH |
| Pydantic | 2.14.3 | Request/response validation | Validates device payloads and threshold forms; pulled in by FastAPI. | HIGH |
| Jinja2 | 3.1.6 | Server-rendered HTML templates (Spanish UI) | Plain templates, no JS build step. | HIGH |
| HTMX | **2.0.11** (vendored `htmx.min.js`) | Forms and partial page updates without writing JS | Mode/threshold forms and alert acknowledge become one-line attributes. Pin 2.x; `npm view htmx.org` shows 2.0.11 as latest. | HIGH |
| sse-starlette | **3.7.0** | Server-Sent Events for live readings | `EventSourceResponse` verified working on 3.14. Browser `EventSource` auto-reconnects. | HIGH |
| python-multipart | 0.0.33 | HTML form parsing | Required by FastAPI for `Form(...)`. | HIGH |

- **NiceGUI 4.0.0** (released 2026-11-04): attractive for one-language UIs, supports 3.14, but it is a major release five days old that removes 3.x APIs and changes prop handling, so tutorials and model knowledge mostly describe older versions. Also forces you to explain a framework that is less standard in "Tecnologias". Reconsider only if the HTMX UI proves slow to build; if used, pin an exact version.
- **Flask 3.1.3:** works, but async/SSE/WebSocket are bolted on (`flask-sock` 0.7.0, threads) and there is no built-in request validation.
- **Django 6.1.3:** auth, admin and ORM are included, which is tempting for login, but live push needs ASGI plus extra pieces, and the project/app/settings ceremony costs more than it saves in a one-week build.
- **Streamlit/Dash/Gradio:** poor fit for login, per-user settings and a device API in the same app.

### Database

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| SQLite | bundled with Python 3.14 (`sqlite3` stdlib) | Single-file database | Zero install, zero service, file can be attached as evidence, runs on the laptop. Set `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON` on every connection (FKs are OFF by default). | HIGH |
| SQLAlchemy | **2.1.8** (2026-11-03) | ORM and `create_all` schema creation | Declarative models double as the schema source for the ER diagram; typed `Mapped[...]` style; 3.14 classifier present, installed fine. Use sync `Session` (FastAPI runs sync endpoints in a threadpool; no async driver needed at this scale). | HIGH |

- **No Alembic.** Schema changes during a one-week build are handled by deleting the `.db` and re-seeding; add a `seed.py` that creates rooms, a demo user and sample thresholds. Export `sqlite3 casa.db .schema > docs/schema.sql` as the "base de datos" deliverable.
- **Data volume:** one reading per sensor per second is ~86k rows/day/sensor, which SQLite handles, but store a row only when the value changes by more than a delta or every N seconds, and index `(sensor_id, ts)`. Reports use SQL `GROUP BY` on time buckets.
- **Not SQLModel (0.0.48):** pre-1.0 wrapper over SQLAlchemy and Pydantic; adds a layer and a second set of docs for no benefit here.
- **Not PostgreSQL/MySQL:** a second service to install and keep running on a laptop that must work offline. **Open question:** confirm the course PDF does not mandate a specific DBMS (the PROJECT.md only says "base de datos"). If it does, Postgres or MySQL is a swap of the connection URL because the ORM is portable.
- **Not raw `sqlite3` only:** valid for a smaller app, but the ORM gives relationships, typed models and cleaner report queries for roughly the same amount of code.

### Authentication

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| pwdlib[argon2] | **0.3.1** | Password hashing (Argon2id) | The current FastAPI docs recommend `pwdlib` (`PasswordHash.recommended()`), verified working: produces `$argon2id$v=19$m=65536,t=3,p=4`. Pulls `argon2-cffi` 25.1.0. | HIGH |
| Starlette `SessionMiddleware` + itsdangerous | 2.2.0 | Signed-cookie login session | Browser app on a LAN: a signed session cookie is the simplest correct choice. Store only `user_id`. Set `SECRET_KEY` from env; `same_site="lax"`; `https_only=False` because the demo is plain HTTP. | HIGH |
| `secrets.compare_digest` (stdlib) | n/a | Device API key check | The ESP32 sends `X-Device-Key`; a shared secret is adequate for a closed demo LAN. | HIGH |

### Frontend assets (all vendored into `static/`, no CDN)

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Pico CSS | 2.1.1 | Classless/semantic, responsive styling | Phone and projector layouts with almost no CSS. Alternative: hand-written CSS. |
| Chart.js | **4.6.1** | Live line charts on the dashboard, history charts in reports | One lib for all in-browser charts; `chart.update()` on each SSE event. Small, no build step. |
| HTMX | 2.0.11 | Partial updates | See backend table. |

### Reports and export

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Chart.js (browser) | 4.6.1 | Charts on the report screen (readings by hour, alerts by type, light on-time by room) | Always |
| `csv` (stdlib) | n/a | CSV export of readings, events, alerts | Always; streamed through a FastAPI `StreamingResponse` |
| fpdf2 | **2.9.0** | Server-generated PDF report | Recommended: deterministic "Descargar PDF" and saved sample reports as test evidence. Pure Python, no system libraries. |
| matplotlib | **3.11.2** (use `matplotlib.use("Agg")`) | Render chart PNGs that fpdf2 embeds | Only inside the PDF path; the PDF cannot embed Chart.js canvases. |
| Browser print CSS (`@media print`) | n/a | Fallback "save as PDF" | If fpdf2 work slips; zero dependencies. |

### Dev, test and tooling

| Library | Version | Purpose | Notes |
|---------|---------|---------|-------|
| pytest | latest | Backend tests (login, thresholds, device sync, alert generation) | Test output doubles as "pruebas" evidence. |
| httpx2 | 2.16.0 | `TestClient` transport and the fake-device script | **Starlette 1.x deprecates `httpx` for its `TestClient`** and prints a warning; install `httpx2`. |
| `tools/fake_device.py` | n/a | Simulates the ESP32 posting random readings and obeying commands | Lets backend and dashboard be built and demoed before the breadboard works. Highest-leverage item for the parallel-work constraint. |

### OpenSCAD (3D house)

| Technology | Version | Purpose | Why | Confidence |
|------------|---------|---------|-----|------------|
| OpenSCAD snapshot | **2026.10.11** (`brew install --cask openscad@snapshot`) | Parametric model to STL | The official "stable" is still **2021.01** (CGAL-only, slow on boolean-heavy models). The Homebrew `openscad` cask was **disabled on 2026-09-01** (fails macOS Gatekeeper check), so the plain `brew install openscad` path is dead. The snapshot has the fast Manifold backend and Apple Silicon builds. | MEDIUM: cask resolved in `brew info`, not installed or run. |
| Official dmg (fallback) | snapshot from openscad.org/downloads | If the cask is blocked or fails | Same app; macOS 12+ universal. Binary is at `/Applications/OpenSCAD*.app/Contents/MacOS/OpenSCAD`; symlink it to `~/.local/bin/openscad`. | MEDIUM |
| BOSL2 | v2.0.785 (2026-11-08), optional | Rounded cuboids, hole/anchor helpers | Use only if rounded corners or attach helpers are wanted; plain `cube`/`difference` is enough for walls, openings, roof and mounts. Vendor a pinned copy into `maqueta/libs/BOSL2` and `use <libs/BOSL2/std.scad>`. A rolling release with frequent updates, so pin it. | MEDIUM |

# one file, Customizer-style parameters at the top, per-sensor-set presets in JSON

# print one part at a time to keep each print short

### Diagrams (text-generated where possible)

| Deliverable | Tool | Version | How |
|-------------|------|---------|-----|
| ER diagram | Mermaid `erDiagram` | mermaid 12.3.0 / `@mermaid-js/mermaid-cli` **12.2.0** | Write `.mmd` text, render with `npx -p @mermaid-js/mermaid-cli mmdc -i er.mmd -o er.png`. Renders via headless Chromium that Puppeteer downloads on first run (needs internet once; Node 26 is present on the Mac). Preview instantly at mermaid.live. |
| System flow / architecture / sequence | Mermaid `flowchart`, `sequenceDiagram` | same | Same pipeline; one `docs/diagrams/*.mmd` per figure, rendered PNG/SVG committed. |
| Connection diagram (ESP32, sensors, LEDs) | **Wokwi** (online editor) | n/a | Its `diagram.json` is text, and Wokwi lists ESP32 DevKit, DHT22, HC-SR04 and PIR as supported parts, so a visual wiring diagram can be generated from a pin list and screenshotted. It also runs MicroPython ESP32 sims, which can test firmware logic before the hardware is on the desk. Needs internet at documentation time only. Verify the exact part type strings in the editor (e.g. `wokwi-hc-sr04`, `wokwi-dht22` are seen in community projects; the PIR type string was not confirmed). |
| Pin map table | Markdown table | n/a | Required regardless of the picture: `GPIO -> component -> wire color`. This is what the documentation actually needs. |
| Offline schematic fallback | schemdraw 0.23 (pure Python) | 0.23 | If Wokwi lacks a part: code-drawn schematic exported to SVG/PNG. |

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Device transport | HTTP poll + JSON | MQTT (Mosquitto + aiomqtt/umqtt) | Extra process, Mosquitto 2.x localhost-only default, and MQTT's benefits do not apply to one device. Reconsider only if there are many ESP32s. |
| Device transport | HTTP poll | WebSocket on ESP32 | Instant commands, but reconnect/heartbeat logic on both ends for a 1 s gain nobody sees. |
| Web framework | FastAPI + Jinja2 + HTMX | NiceGUI 4.0.0 | Brand-new major with breaking changes; less mainstream to document. Valid fallback with an exact pin. |
| Web framework | FastAPI | Flask 3.1.3 | Async push is awkward; no built-in validation. |
| Web framework | FastAPI | Django 6.1.3 | Heavier than a one-week project needs; live push needs extra ASGI work. |
| Live push | SSE | WebSocket | Unidirectional need; SSE reconnects for free. |
| ORM | SQLAlchemy 2.1.8 | SQLModel 0.0.48 | Pre-1.0 extra layer. |
| DB | SQLite | PostgreSQL/MySQL | Extra service on an offline laptop; revisit only if the PDF mandates it. |
| Migrations | none (`create_all` + seed) | Alembic 1.20.1 | Schema churn is handled by recreating the file. |
| Password hashing | pwdlib[argon2] | passlib / bcrypt direct | Unmaintained / 72-byte footguns. |
| Session | Signed cookie | JWT | No benefit for a same-origin browser app. |
| Charts (live) | Chart.js | Plotly 7.1.0 | Heavy bundle; Python 3.14 not in classifiers; static export friction. |
| PDF | fpdf2 + matplotlib | WeasyPrint 70.0 / ReportLab 5.1.0 | System libs on macOS / more verbose. |
| 3D | OpenSCAD snapshot | OpenSCAD 2021.01 stable | Old, slow CGAL-only; Homebrew cask disabled. |
| Diagrams | Mermaid + Wokwi | draw.io / Fritzing by hand | Not text-generated; harder to revise when sensors change. |

## Installation

# --- Backend (project root) ---

# Run (single worker; must listen on all interfaces so the ESP32 can reach it)

# --- Frontend assets (once, while online) ---

# --- Firmware ---

# --- 3D ---

# --- Diagrams ---

## What NOT to Use

| Do not use | Reason |
|------------|--------|
| `requests`/`urequests` blocking calls in the main asyncio loop | A dead backend freezes sensor reads and lights up to the socket timeout |
| ADC2 pins for the LDR | Raises an exception while Wi-Fi is on |
| mDNS (`casa.local`) from the ESP32 | Client-side resolution on MicroPython ESP32 not documented; use a configured IP |
| Any CDN script/font/CSS | Defense has no internet |
| `uvicorn --workers N` | In-memory SSE fan-out requires one process |
| MicroPython preview/nightly builds | Not stable; v1.29.0 is current |
| `brew install openscad` (formula/cask `openscad`) | Disabled 2026-09-01 (Gatekeeper) |
| Cloud IoT platforms, Firebase, Blynk, ThingsBoard | Needs internet; out of scope per PROJECT.md |

## Verification Performed

- **PyPI JSON API (2026-11-09):** versions and Python classifiers for every package listed; FastAPI 0.162.2, Starlette 1.10.0, SQLAlchemy 2.1.8, NiceGUI 4.0.0 (2026-11-04), esptool 5.6.0, mpremote 1.29.0, pwdlib 0.3.1, fpdf2 2.9.0, matplotlib 3.11.2 all list Python 3.14.
- **Install and import test** in a fresh `uv venv --python 3.14` on Python 3.14.7 (macOS arm64): fastapi, uvicorn[standard], sqlalchemy, jinja2, pwdlib[argon2], sse-starlette, python-multipart, itsdangerous, matplotlib, fpdf2, pytest, httpx, mpremote, esptool all installed; `PasswordHash.recommended()` hash/verify round trip passed; `SessionMiddleware` imported; an `EventSourceResponse` endpoint returned 200 through `TestClient`. This surfaced the `httpx` to `httpx2` deprecation in Starlette 1.x.
- **npm registry:** htmx.org 2.0.11, chart.js 4.6.1, @mermaid-js/mermaid-cli 12.2.0, mermaid 12.3.0, @picocss/pico 2.1.1.
- **micropython.org ESP32_GENERIC page:** v1.29.0 (2026-08-24) is latest stable; offset 0x1000; v1.30.0-preview is nightly only.
- **Not run (no hardware or not installed):** the MicroPython `aiohttp` client against uvicorn, the ADC/DHT code, OpenSCAD itself, and Wokwi part names. These are flagged MEDIUM and should be settled by a short spike in the first firmware phase.

## Sources

- https://micropython.org/download/ESP32_GENERIC/ (firmware v1.29.0, flash command) - HIGH
- https://github.com/micropython/micropython/releases/tag/v1.29.0 (release notes, ESP-IDF 5.5.2) - HIGH
- https://docs.micropython.org/en/latest/esp32/quickref.html (Wi-Fi, DHT, ADC1/ADC2 and Wi-Fi conflict, PWM, WebREPL) - HIGH
- https://docs.micropython.org/en/latest/reference/mpremote.html (mpremote commands) - HIGH
- https://github.com/micropython/micropython-lib/tree/master/python-ecosys and the `aiohttp` package README/source (client only, HTTP/1.0, no timeouts, `ws_connect` present) - HIGH for what the source says, MEDIUM for how it behaves on device
- https://pypi.org/pypi/<package>/json for each Python package, https://registry.npmjs.org/<package>/latest for JS packages - HIGH
- https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/ (pwdlib recommended) - HIGH
- https://docs.sqlalchemy.org/en/21/changelog/migration_21.html (2.1 changes; the last ~46k characters of the page were not read) - HIGH
- https://github.com/zauberzeug/nicegui/releases/tag/v4.0.0 (NiceGUI 4.0.0 breaking changes) - HIGH
- Homebrew (`brew info --cask openscad`, `openscad@snapshot`): `openscad` disabled 2026-09-01, snapshot 2026.10.11 - HIGH
- https://openscad.org/downloads.html and https://en.wikibooks.org/wiki/OpenSCAD_User_Manual/Using_OpenSCAD_in_a_command_line_environment (CLI flags, snapshots) - MEDIUM; OpenSCAD stable-still-2021.01 corroborated by mailing-list/Wikipedia search results - MEDIUM
- https://github.com/BelfrySCAD/BOSL2/releases (v2.0.785) - HIGH for version, no minimum-OpenSCAD statement found
- https://docs.wokwi.com/getting-started/supported-hardware (ESP32, DHT22, HC-SR04, PIR listed) - MEDIUM
- MicroPython forum/mDNS threads and macOS CH340/CP210x vendor pages (mDNS client resolution undocumented; CH340 built in since macOS 10.14) - LOW to MEDIUM, community sources, no macOS 26 confirmation

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
