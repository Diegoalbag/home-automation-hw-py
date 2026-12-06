# Requirements: Casa Domótica — Proyecto Integrador

**Defined:** 2026-11-12
**Core Value:** In the live defense, a sensor change on the maqueta visibly changes the lights and appears in the app, and a setting changed in the app changes how the house behaves.

## v1 Requirements

Requirements for the graded delivery. Each maps to roadmap phases.

### Authentication (AUTH)

- [x] **AUTH-01**: User can register an account with username and password
- [x] **AUTH-02**: User can log in and stay logged in across page reloads
- [x] **AUTH-03**: User can log out from any page
- [ ] **AUTH-04**: Pages other than login/registration require a logged-in user, and passwords are stored hashed

### Control & Configuration (CTRL)

- [ ] **CTRL-01**: User can switch each room between Auto and Manual mode
- [ ] **CTRL-02**: In Manual mode, user can turn a room's light on/off from the app and the maqueta LED follows within ~2 s
- [ ] **CTRL-03**: User can edit a room's Auto rule (sensor, comparison, threshold, hysteresis) and the ESP32 applies the new rule
- [x] **CTRL-04**: User can configure each sensor (name, room, unit, enabled, valid min/max), seeing its live value beside the inputs
- [x] **CTRL-05**: User can edit global parameters (sync interval, device-offline timeout)

### Device: ESP32 firmware (DEV)

- [ ] **DEV-01**: ESP32 reads its sensors and switches each room's light by the Auto rule, without flicker near the threshold (hysteresis and minimum on/off time)
- [ ] **DEV-02**: ESP32 keeps applying its last-received configuration when the backend or hotspot is unavailable, including after a reboot
- [ ] **DEV-03**: ESP32 reports readings, light state and events to the backend about once per second and picks up configuration changes
- [ ] **DEV-04**: ESP32 reconnects on its own when the hotspot or backend returns, with no reflash; the backend address can be updated with one command
- [x] **DEV-05**: A simulator that speaks the same protocol and uses the same rule engine can stand in for the ESP32, so the app works and can be demoed without hardware

### Live Dashboard (LIVE)

- [ ] **LIVE-01**: User sees each room's sensor readings and light state update live, without reloading the page
- [ ] **LIVE-02**: User sees whether the ESP32 is online and how long ago its last signal arrived ("última señal hace N s")
- [ ] **LIVE-03**: Each room card shows why its light is in its current state (e.g. "Auto: luminosidad 120 < umbral 300", "Manual desde la app")
- [ ] **LIVE-04**: User sees an event timeline of light, mode, configuration and connection changes

### Data Storage (DATA)

- [ ] **DATA-01**: Sensor readings are stored in the database (downsampled so the table stays small)
- [ ] **DATA-02**: Events (light changed, mode changed, configuration changed, device online/offline, login) are stored with server timestamps
- [ ] **DATA-03**: The database holds users, rooms, sensors, rules, configuration, readings, events and alerts, and its schema is exported as `schema.sql` for delivery

### Alerts (ALRT)

- [ ] **ALRT-01**: A "dispositivo desconectado" alert opens when the ESP32 is silent for 15 s and resolves itself when it returns
- [ ] **ALRT-02**: An out-of-range alert opens when a reading falls outside the sensor's valid min/max
- [ ] **ALRT-03**: A sensor-stale alert opens when an enabled sensor stops reporting while the ESP32 is online
- [ ] **ALRT-04**: User can list alerts filtered by status and acknowledge them; only one alert stays open per type and source

### History & Reports (RPT)

- [ ] **RPT-01**: User can browse reading and event history filtered by room, sensor and date, with pagination
- [ ] **RPT-02**: User can view a chart of each sensor's values over time
- [ ] **RPT-03**: User can open a printable summary report (min/avg/max per sensor, hours each light was on, alert counts) and save it as PDF from the browser
- [ ] **RPT-04**: Demo history can be seeded so charts and reports are not empty, and seeded rows are clearly labelled as simulated

### Maqueta (MAQ)

- [ ] **MAQ-01**: A parametric OpenSCAD model generates a modular house (base with cable cavity, one module per room, split roof) as STL parts that each print in about 6 hours or less — *Satisfied by the user's own printed single-room maqueta (Sala); no parametric model is produced (D-01, 2026-11-14).*
- [ ] **MAQ-02**: A small tolerance-test print validates the LED, sensor and snap-fit dimensions before the full print — *Satisfied by the user's own print; fit was validated on the finished maqueta (D-01).*
- [ ] **MAQ-03**: The assembled maqueta has light per room driven through transistors, sensors mounted, and no light bleed between rooms — *Single room (Sala): one transistor light channel; the between-rooms light-bleed clause does not apply (D-01, D-06).*
- [ ] **MAQ-04**: ESP32 connects to the laptop over the real phone hotspot from a cold boot, with the macOS firewall allowing it
- [ ] **MAQ-05**: Thresholds are calibrated in the presentation room using live raw values in the app

### Formal Deliverables (DOC)

- [ ] **DOC-01**: A Spanish draft covers all 16 sections of the course template, written from the real project, with placeholders for the user's personal details, photos and conclusions
- [ ] **DOC-02**: Design artifacts exist: maqueta design, component list, connection diagram with pin table, main screens, ER diagram, system flow — *Maqueta design = photos of the printed maqueta plus a simple floor-plan sketch (D-01).*
- [ ] **DOC-03**: A test table with evidence covers data registration, sensors, database connection, reports, alerts and the maqueta, traced to these requirements
- [ ] **DOC-04**: Spanish presentation slides exist for the final defense
- [ ] **DOC-05**: A demo script, rehearsal checklist, backup demo video plan and code freeze are prepared
- [ ] **DOC-06**: A code walkthrough and Q&A guide lets the user explain every module at the defense

### Quality (QUAL) — non-functional

- [ ] **QUAL-01**: The app works with no internet connection: every CSS, JS and font asset is served locally
- [ ] **QUAL-02**: The UI is in Spanish and readable on a projector (1280×720) and a phone
- [x] **QUAL-03**: Forms validate input and show clear Spanish error messages

## v2 Requirements

Deferred. Tracked but not in the current roadmap. Candidates for the documentation's "Recomendaciones" section.

### Extras

- **EXT-01**: "Pendiente / aplicado" status confirming the ESP32 received a configuration change
- **EXT-02**: CSV export of history
- **EXT-03**: Per-sensor calibration offset
- **EXT-04**: Automatic laptop IP discovery (UDP broadcast) when the hotspot IP changes
- **EXT-05**: Invalid-reading alert for failed sensor reads
- **EXT-06**: Alert count badge in the navigation bar
- **EXT-07**: Server-generated PDF report file

## Out of Scope

| Feature | Reason |
|---------|--------|
| Moving parts (servo door or window) | Extra printing, wiring and calibration; doesn't fit under one week |
| Buzzer or other non-light actuators | Lights alone satisfy "respuesta automatizada"; alerts live in the app |
| Native mobile or desktop app | Responsive web dashboard covers phone use; the spec requires one app type |
| Cloud deployment | Demo must not depend on internet |
| Custom rule builder, schedules, scenes | Per-room threshold rules satisfy parametrización |
| Multiple roles / permissions | Single user type is enough for the assignment |
| Email, SMS or push notifications | Needs internet and services; alerts shown in the app |
| Dimming, PWM or RGB lighting | On/off is enough to show automation |
| MQTT broker | Extra moving part on demo day; HTTP sync is enough for one device |
| OTA firmware updates | Firmware is uploaded over USB with mpremote |
| Password recovery, OAuth | Not needed for a single-user local demo |
| AI features | Not required; listed as a future improvement |
| Sensor add/delete wizard | Real sensors are seeded; the UI edits and enables/disables them |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| AUTH-01 | Phase 2 | Complete |
| AUTH-02 | Phase 2 | Complete |
| AUTH-03 | Phase 2 | Complete |
| AUTH-04 | Phase 2 | Pending |
| CTRL-01 | Phase 2 | Pending |
| CTRL-02 | Phase 2 | Pending |
| CTRL-03 | Phase 2 | Pending |
| CTRL-04 | Phase 3 | Complete |
| CTRL-05 | Phase 3 | Complete |
| DEV-01 | Phase 1 | Pending |
| DEV-02 | Phase 2 | Pending |
| DEV-03 | Phase 2 | Pending |
| DEV-04 | Phase 2 | Pending |
| DEV-05 | Phase 2 | Complete |
| LIVE-01 | Phase 2 | Pending |
| LIVE-02 | Phase 2 | Pending |
| LIVE-03 | Phase 2 | Pending |
| LIVE-04 | Phase 3 | Pending |
| DATA-01 | Phase 3 | Pending |
| DATA-02 | Phase 3 | Pending |
| DATA-03 | Phase 1 | Pending |
| ALRT-01 | Phase 3 | Pending |
| ALRT-02 | Phase 3 | Pending |
| ALRT-03 | Phase 3 | Pending |
| ALRT-04 | Phase 3 | Pending |
| RPT-01 | Phase 3 | Pending |
| RPT-02 | Phase 3 | Pending |
| RPT-03 | Phase 3 | Pending |
| RPT-04 | Phase 3 | Pending |
| MAQ-01 | Phase 1 | Pending |
| MAQ-02 | Phase 1 | Pending |
| MAQ-03 | Phase 4 | Pending |
| MAQ-04 | Phase 1 | Pending |
| MAQ-05 | Phase 4 | Pending |
| DOC-01 | Phase 4 | Pending |
| DOC-02 | Phase 3 | Pending |
| DOC-03 | Phase 4 | Pending |
| DOC-04 | Phase 4 | Pending |
| DOC-05 | Phase 4 | Pending |
| DOC-06 | Phase 4 | Pending |
| QUAL-01 | Phase 2 | Pending |
| QUAL-02 | Phase 2 | Pending |
| QUAL-03 | Phase 3 | Complete |

**Coverage:**

- v1 requirements: 43 total
- Mapped to phases: 43
- Unmapped: 0 ✓

---
*Requirements defined: 2026-11-12*
*Last updated: 2026-11-14 after Phase 1 planning (D-01 annotations)*
