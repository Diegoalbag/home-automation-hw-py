# Phase 1: Print Started and Hotspot Proven - Context

**Gathered:** 2026-11-14
**Status:** Ready for planning

<domain>
## Phase Boundary

**Scope changed during discussion:** the user has already designed and printed the maqueta. It is a **single main living room (sala)**: one open-front room with a pitched roof, printed furniture, two side windows, a round window and a door opening, and small holes in the side walls. Phase 1 no longer includes OpenSCAD, the tolerance coupon or slicer estimates.

Phase 1 now delivers the software foundation the next phases build on:

1. **Hotspot and network spike:** the real ESP32 cold-boots, joins the real phone hotspot, and reaches the laptop's `/ping` on `0.0.0.0:8000` through the macOS firewall. A firmware spike shows the control loop keeps running while `/ping` is unreachable (asyncio streams with a hard timeout).
2. **Sync contract:** `POST /api/device/sync`, its JSON shapes and the config document are written down.
3. **Database foundation:** SQLAlchemy models (users, devices, rooms, sensors, rules, settings, readings, events, alerts) with `schema.sql` exported.
4. **Shared rule engine:** `shared/engine.py`, pure Python, with pytest on the laptop. It runs on the ESP32 so that on the breadboard the real sensors (LDR, PIR, HC-SR04) switch the living-room LED without flicker.

Requirements in scope: DEV-01, DATA-03, MAQ-04. MAQ-01 and MAQ-02 are satisfied by the user's own printed maqueta. Record this as a decision; no code is needed.

Not in this phase: login, the dashboard, Auto/Manual from the app, offline config persistence and reconnect (Phase 2), alerts, history and reports (Phase 3).

</domain>

<decisions>
## Implementation Decisions

### Maqueta and roadmap scope
- **D-01:** The maqueta is already printed by the user and is a single living room. Drop plan 01-01 (OpenSCAD model, tolerance coupon, slicer estimates). The OpenSCAD renders in DOC-02 ("maqueta design") become photos of the real maqueta plus a simple floor-plan sketch. ROADMAP.md Phase 1 criteria 1-2 and the Phase 1 plan list must be updated to match.
- **D-02:** Phase 1 should be re-planned as 2 plans: (a) hotspot and firmware network spike, plus `pins.py`; (b) sync contract, models with `schema.sql`, the shared engine with pytest, and the engine running on the breadboard. The planner may split differently if that's clearer.

### Sensors and hardware
- **D-03:** The sensors are an **LDR** (analog, ADC1 pin, GPIO 32-39), a **PIR HC-SR501** (digital) and an **HC-SR04** ultrasonic (distance, via `machine.time_pulse_us`). No DHT. The drivers needed are `adc`, `digital` and `hcsr04`.
- **D-04:** HC-SR501 wiring: VCC on 5V/VIN, OUT (3.3 V logic) straight to a GPIO. Jumper on **H (repeat trigger)**, time-delay pot at minimum (~3 s), sensitivity pot at minimum. The firmware ignores the PIR for a ~60 s warm-up after boot. Hold time lives in software (the engine), not on the pot.
- **D-05:** HC-SR04 wiring: it runs on 5 V, so its ECHO output is 5 V. It needs a voltage divider (for example 1 kΩ / 2 kΩ) or a level shifter before the ESP32 GPIO. Put this in the `pins.py`/wiring notes. Readings that time out are treated as "no object" (out of range), not as an error that crashes the loop.
- **D-06:** **One light channel** for the living room: one GPIO through one transistor/MOSFET to the LED group (per the research decision on LED driving).
- **D-07:** The ESP32 variant is still unconfirmed. The first spike step runs `esptool chip-id`, and ADC1 pin choices follow the result.
- **Supersession note (2026-11-15, user board decision; see `docs/decisiones.md` DEC-07 and the RESEARCH "ESP8266 Addendum"):** the board is an ESP8266EX, not an ESP32. D-03's "ADC1 pin, GPIO 32-39" is replaced by the single analog input `ADC(0)` / pin A0 (the sensor list and drivers are unchanged). D-07's chip-id-first order still holds and is met by `VARIANT = "ESP8266EX"` with the chip-id digest in `firmware/pins.py` (Plan 01-05); its "ADC1 pin choices" clause is void. The decisions above keep their original wording as the record of the discussion.

### Data model
- **D-08:** Keep the schema **generic** (rooms, sensors, rules tables, config-as-data, no sensor-specific `if` branches) and seed it with **one room**, "Sala", with its 3 sensors and 1 light. This keeps the ER diagram and documentation strong and leaves room to extend. — **Reversibility:** costly — the sync contract, seed, engine config shape and later UI all assume the generic rooms/sensors/rules model.

### Auto rule (engine semantics)
- **D-09:** The default Auto rule for Sala: **light ON when it is dark (LDR) AND presence is detected (HC-SR04 distance < threshold OR PIR motion)**. The light stays ON for a **hold time** (N seconds, default about 20-30 s) after the last presence detection, and turns OFF once the hold expires or it is no longer dark.
- **D-10:** The engine must express "all of [required conditions] AND any of [presence triggers]". A flat any/all list isn't enough. The research config shape (`combine`, `rules[]`) is extended to support this, for example `require` (all) plus `trigger` (any) plus `hold_s`, or one level of grouping. The planner picks the concrete JSON shape and writes it into the sync contract. — **Reversibility:** costly — the config document shape is shared by firmware, simulator, backend and the Phase 2 rule editor.
- **D-11:** The LDR uses hysteresis (separate on/off thresholds) and a moving average. The light keeps a minimum on/off dwell time. The HC-SR04 threshold is a distance in cm (default about 10 cm, "hand in the room"), with a small median/average filter. All thresholds and the hold time are config values that the app can edit in Phase 2.
- **D-12:** The demo gesture is a hand entering the room, which the HC-SR04 detects reliably even when the hand is still. The PIR is a secondary motion trigger and a dashboard reading.

### Network and hotspot
- **D-13:** The phone is not fixed. Firmware uses a **list of known Wi-Fi networks** (phone hotspot plus a backup) and a **backend host/IP setting changeable with one `mpremote` command**. The design works with iPhone (with "Maximize Compatibility" on, for 2.4 GHz) or Android (band set to 2.4 GHz). Secrets live in a device-side config file, not in committed code.

### Claude's Discretion
- Repository layout (`firmware/`, `shared/`, `backend/`, `tools/`, `docs/`), following `.planning/research/ARCHITECTURE.md` § Recommended Project Structure.
- Exact GPIO numbers in `pins.py`, chosen around ADC1, input-only and strapping-pin constraints once the chip variant is known.
- The concrete JSON shape for the require/trigger/hold rule (D-10), and default numeric values for thresholds, hysteresis, dwell and hold.
- Whether the firmware HTTP client is the micropython-lib `aiohttp` client or a small `asyncio.open_connection` HTTP/1.0 helper. Settle this in the spike.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project scope and requirements
- `.planning/PROJECT.md` — project vision, constraints (offline demo, Spanish, solo, under one week)
- `.planning/REQUIREMENTS.md` — DEV-01, DATA-03, MAQ-04 (Phase 1), plus Phase 2 requirements the contract must anticipate
- `.planning/ROADMAP.md` § Phase 1 — goal, success criteria 3-5, gates (criteria 1-2 superseded by D-01)

### Architecture and contract
- `.planning/research/SUMMARY.md` — resolved conflicts table (sync endpoint/header names, desired-state manual, asyncio streams, LED driving) and the sync contract summary
- `.planning/research/ARCHITECTURE.md` § Where Automation Decisions Live, § Config document, § Device -> backend transport, § Network at the Defense, § Keeping Firmware and App Sensor-Agnostic, § Recommended Project Structure, § Pattern 2 (control loop independent of connectivity), § Minimal Relational Schema
- `.planning/research/STACK.md` — pinned versions (MicroPython 1.29.0, esptool 5.6.0, mpremote 1.29.0, FastAPI 0.162.2, SQLAlchemy 2.1.8, Python 3.14.7, httpx2 for TestClient)

### Hardware and network pitfalls
- `.planning/research/PITFALLS.md` § Pitfalls 1-3 (hotspot, reachability, macOS firewall), § Pitfall 4 (ADC2/strapping pins), § Pitfall 5-6 (LED driving, power), § Pitfall 7 (calibration, LDR feedback, PIR at scale), § Pitfall 8 (MicroPython blocking/memory)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- None. The repository is greenfield (only `.planning/` exists).

### Established Patterns
- None yet. Phase 1 establishes them: config-as-data, a pure-Python shared engine with no `machine` imports, and `pins.py` as the single pin source.

### Integration Points
- `shared/engine.py` is imported by the firmware, the Phase 2 simulator and pytest. It must stay MicroPython-compatible (no dataclasses, typing-only imports guarded, no f-string features beyond what MicroPython 1.29 supports).
- The sync contract doc is the reference for the Phase 2 backend, firmware and simulator.

</code_context>

<specifics>
## Specific Ideas

- The maqueta is one open-front room with a pitched roof (user photo, 2026-11-14). The LDR must be shielded from the room's own LED, for example facing out of a window or mounted on the roof, so the light it turns on doesn't switch itself off.
- The PIR's ~110° cone sees people outside the open front. Shroud it with a short tube or tape, mount it on the ceiling or back wall pointing at the floor, and set sensitivity to minimum. If it still false-triggers, remove the Fresnel dome to shorten its range.
- Aim the HC-SR04 across the room so the opposite wall reads beyond the threshold.
- The demo story is: "it's dark, a hand enters the living room, the light turns on, then turns off after the hold time."

</specifics>

<deferred>
## Deferred Ideas

- Updating ROADMAP.md and REQUIREMENTS.md to reflect the single-room, already-printed maqueta (MAQ-01/MAQ-02 satisfied by the user's print; MAQ-03's "no light bleed between rooms" no longer applies; DOC-02's "OpenSCAD renders" become photos). Do this with `/gsd-phase` edit or during plan-phase.

</deferred>

---

*Phase: 01-print-started-and-hotspot-proven*
*Context gathered: 2026-11-14*
