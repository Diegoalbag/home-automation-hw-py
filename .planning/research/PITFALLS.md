# Pitfalls Research

**Domain:** ESP32 + MicroPython sensor-driven lighting maqueta (3D printed), Python web dashboard on a laptop, live defense over a phone hotspot, solo student, under one week
**Researched:** 2026-11-09
**Confidence:** MEDIUM-HIGH (ESP32 pin/ADC/MicroPython behavior is HIGH from Espressif/MicroPython docs and long-standing community knowledge; phone-hotspot specifics and PIR/Wi-Fi noise are MEDIUM, from forum reports; 3D-print tolerances are MEDIUM, from general FDM practice and not verified against the user's printer)

## How to read this file

Phase labels below are suggested roadmap buckets. Map them to the real roadmap names when it exists.

| Label | Meaning |
|-------|---------|
| **P-FAB** | Fabrication kickoff: OpenSCAD model, test coupon, print start (Day 0-1, critical path) |
| **P-NET** | Network and hardware bring-up spike: Wi-Fi, hotspot, firewall, pin map (Day 0-1) |
| **P-FW** | Firmware core: sensors, lights, rules, offline behavior |
| **P-BE** | Backend, database, device API |
| **P-UI** | Dashboard, login, Auto/Manual, alerts, reports |
| **P-INT** | Assembly into the printed house and integration |
| **P-DOC** | Documentation and evidence (runs continuously, not at the end) |
| **P-DEF** | Calibration at the venue, rehearsal, backup plan, defense hardening |

Top five failure modes for a live defense, in priority order:

1. Laptop and ESP32 cannot talk over the hotspot (band, client isolation, firewall, changed IP). Pitfalls 1, 2, 3.
2. The print is not ready, or fails, and there is no fallback. Pitfalls 9, 10.
3. Thresholds tuned at home do nothing in the classroom light, so the demo shows no visible change. Pitfall 7.
4. Hardware wiring that works on the breadboard fails in the house or after transport (loose Dupont wires, brownouts, wrong pins). Pitfalls 4, 5, 6, 11.
5. Evidence and documentation are produced at the last minute, and the student cannot explain AI-generated code. Pitfalls 14, 15.

---

## Critical Pitfalls

### Pitfall 1: The ESP32 cannot join the phone hotspot (2.4 GHz, naming, WPA mode, hotspot sleep)

**What goes wrong:**
The ESP32 (original ESP32 and S3/C3 included) is 2.4 GHz only. If the phone advertises only 5 GHz, the SSID never appears in `wlan.scan()` and `connect()` loops forever with `STAT_NO_AP_FOUND`. Specific traps:
- iPhone 12 and newer: Personal Hotspot defaults to 5 GHz-capable mode. The "Maximize Compatibility" toggle forces 2.4 GHz. Forum reports say the ESP32 may fail until it is on, and some reports say toggling it off and on or keeping the Personal Hotspot screen open during the first connection helps. One MacRumors user reports tethering stays flaky even with it on. (MEDIUM)
- iPhone default name is `Diego’s iPhone` with a typographic apostrophe (U+2019) and spaces. Typing a straight `'` in `config.py` gives a silent SSID mismatch.
- Android: hotspot "AP band" may be set to 5 GHz or "Auto". Battery saver and "turn off hotspot automatically when no devices are connected" kill the hotspot mid-session.
- Phone hotspots turn off when no client is connected for a while. The laptop is the only other client and may sleep.
- WPA3 or "WPA2/WPA3" transition modes on some phones can break older ESP32 firmware builds. Use plain WPA2-PSK.

**Why it happens:**
It works on the home router, so nobody tests the phone hotspot until the day before the defense.

**How to avoid:**
- Rename the hotspot to a short ASCII name with no spaces or emoji (for example `casa-demo`) and a plain ASCII password of at least 8 characters. Set Android band to 2.4 GHz and WPA2. Turn on "Maximize Compatibility" on iPhone. Disable hotspot auto-off and battery saver. Keep the phone plugged in with the screen unlocked.
- Firmware logs `wlan.status()` and the result of `wlan.scan()` (SSID list) over serial, so a failure is diagnosable in seconds.
- Config holds a list of known networks (home router, hotspot A, hotspot B). The ESP32 scans and connects to the first one visible. A second phone or a classmate's hotspot becomes a real fallback, not a rewrite.
- Test the exact phone, exact SSID and exact settings that will be used at the defense, in Phase P-NET, and repeat the check on the morning of the defense.

**Warning signs:**
`wlan.scan()` returns nothing or does not list the hotspot; `OSError: Wifi Internal Error`; status stuck at `STAT_NO_AP_FOUND` (201) or wrong-password (202) even though the password is right; works only while the Personal Hotspot settings page is open.

**Phase to address:** P-NET (first), re-verify in P-DEF.

---

### Pitfall 2: Laptop cannot be reached from the ESP32 (client isolation, changed IP, server bound to localhost, AirPlay on port 5000)

**What goes wrong:**
Even when the ESP32 is on the hotspot, its HTTP requests to the laptop fail or time out.
- **Bind address:** `flask run`, `uvicorn` and similar default to `127.0.0.1`. The phone browser and ESP32 get connection refused. Must bind `0.0.0.0`.
- **Dynamic IP:** the iPhone hotspot hands out addresses in `172.20.10.0/28` (about 14 usable). The laptop's address can change every time it rejoins, and the ESP32 keeps posting to the old hardcoded IP. Everything looks "up" on both sides while no data arrives. (MEDIUM, from known hotspot behavior)
- **Client isolation:** some Android phones and vendor ROMs isolate hotspot clients from each other, so device-to-laptop traffic is silently dropped while internet access still works. iPhone hotspot generally allows client-to-client traffic, but this should be tested, not assumed. (MEDIUM/LOW, vendor-dependent)
- **macOS port 5000/7000:** AirPlay Receiver listens on 5000 (and 7000) since Monterey. Flask's default port 5000 collides. Use a different port such as 8000 or 5001. (HIGH)
- **No mDNS lookup on the ESP32:** do not rely on `casa.local` resolving from MicroPython. Use the numeric IP.

**Why it happens:**
Everything is developed with laptop and ESP32 on a home router with a stable address and no isolation.

**How to avoid:**
- Make the ESP32 the initiator: it polls or posts to the backend (`POST /api/device/readings`, `GET /api/device/sync`). The ESP32 never needs to be reachable, so its own changing IP does not matter, and there is no ESP32-hosted web server to maintain.
- Backend prints its reachable URL(s) at startup (all non-loopback IPv4 addresses and the port) and also shows it in the app header, so the laptop IP is visible in one glance.
- Backend IP lives in an editable `config.json` on the ESP32 (not hardcoded in code), changeable in under a minute with `mpremote cp`. Better: UDP broadcast discovery. The ESP32 broadcasts a "where is the server" packet on the hotspot subnet and the backend answers with its IP and port. Keep the manual config as fallback. If you build discovery, build it after the manual path works.
- A 30-second "network smoke test" script is the first thing built in P-NET: ESP32 does `GET /ping` to the laptop and the phone browser opens the dashboard URL. If either fails, resolve it before writing any other feature.
- If the phone isolates clients, switch to the other phone/OS hotspot (Android vs iPhone) or use a small travel router as the contingency network. This is a Day 1 decision, not a defense-day discovery.

**Warning signs:**
`OSError: [Errno 113] EHOSTUNREACH` or `ETIMEDOUT` from the ESP32 while the phone browser also fails to open the laptop URL; server logs show no incoming request at all; works after switching back to home Wi-Fi.

**Phase to address:** P-NET, then P-BE (print URL at startup), P-DEF (re-verify on-site).

---

### Pitfall 3: macOS firewall and privacy prompts block the ESP32

**What goes wrong:**
macOS Application Firewall asks "Do you want the application python to accept incoming network connections?" the first time a new Python binary listens. If the dialog is dismissed, hidden behind a full-screen app or projector mirroring, or answered "Deny", every inbound connection from the ESP32 and the phone is blocked. Each virtualenv or Homebrew Python upgrade can be a new binary needing a new allow. A Sequoia thread reports LAN connections blocked even with the app listed as allowed (unverified, no authoritative Apple source). Python 3.14 is brand new here; confirm wheels exist for every dependency before committing to it, or use a pinned 3.12/3.13 venv. (MEDIUM)

**Why it happens:**
The dialog only appears on first listen and is easy to miss. The developer's own browser uses `localhost`, which the firewall never blocks, so the app "works" in every local test.

**How to avoid:**
- In P-NET, run the server from the final venv and click Allow on the prompt. Then verify from a different device (phone browser, ESP32) rather than from the laptop itself.
- Check System Settings, Network, Firewall, Options: the real Python binary (resolve the venv symlink) is set to "Allow incoming connections". If it still fails, turn the firewall off for the defense (it is a private phone hotspot) and note it in "Recomendaciones" or "Limitaciones" in the documentation.
- Disable VPNs and campus security agents on the laptop for the demo, as they can reroute the `172.20.10.x` subnet.
- Disable macOS notifications (Focus mode), screen saver and sleep during the demo (`caffeinate -dimsu` in a terminal). Wi-Fi drops when the lid is closed.

**Warning signs:**
Requests from the phone browser hang; `curl http://<laptop-ip>:8000/ping` from another device fails while `curl localhost` works; the firewall prompt appeared once and nobody remembers the answer.

**Phase to address:** P-NET (verify), P-DEF (verify again with the final venv and the exact launch command).

---

### Pitfall 4: ADC2 pins, input-only pins and strapping pins chosen without a pin map

**What goes wrong:**
- **ADC2 and Wi-Fi:** on the original ESP32, ADC2 (GPIO 0, 2, 4, 12-15, 25-27) shares hardware with the Wi-Fi driver. Analog reads on these pins fail or return garbage once Wi-Fi is active. A LDR or analog sensor wired to e.g. GPIO 25-27 works on the breadboard before `wlan.active(True)` and then breaks. (HIGH, Espressif docs). Digital use of ADC2 pins is fine. Use ADC1 (GPIO 32-39) for every analog input.
- **Input-only pins:** GPIO 34, 35, 36, 39 (and 37, 38 on some boards) cannot be outputs and have no internal pull-up/pull-down. A PIR or button on them without an external pull resistor floats; an LED on them never lights.
- **Flash pins:** GPIO 6-11 are wired to the SPI flash. Never use them; the board crashes or reboots.
- **Strapping pins:** GPIO 0 (low at reset enters download mode), GPIO 2 (must be low/floating at boot; drives the onboard LED on many boards), GPIO 12 (high at boot selects the wrong flash voltage and causes boot loops on typical modules), GPIO 15 (low silences boot log), GPIO 5. A sensor or LED driver that holds one of these at the wrong level at power-up produces a board that boots only when the wire is unplugged. (HIGH)
- **Board variant:** an S2/S3/C3 has different ADC channels and pin restrictions, and needs a different MicroPython build and flash offset (ESP32 original writes at `0x1000`, S3/C3 at `0x0`). Confirm the exact chip before pin planning.

**Why it happens:**
Pins are picked by where the jumper wire reaches on the breadboard rather than from a pin plan.

**How to avoid:**
- Write the pin map once, before wiring, in a single `pins.py`. Defaults that are safe on a classic ESP32 DevKit:
  - Outputs (LED drivers): 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33.
  - Analog inputs (LDR, soil, gas, etc.): 32-39 only (ADC1). Avoid 34-39 for anything needing a pull-up unless an external resistor is fitted.
  - Digital sensor data (DHT, PIR out, reed): 4, 13, 14, 16-19, 21-23, 25-27 (watch strapping state for 12, 15, 2, 0).
  - Never: 6-11. Avoid at boot: 0, 2, 12, 15.
- Use the same pin map on the breadboard from Day 1 so moving to the maqueta is only re-wiring, not re-designing.
- Print the pin table into the documentation's connection diagram section. It will be asked about.

**Warning signs:**
Analog value jumps to 0 or 4095 (or stuck) only after Wi-Fi connects; board will not boot with a sensor plugged in, boots fine when unplugged; `Flash read err` or a boot loop right after adding a wire; `ValueError: pin does not support ...` or an output that never changes.

**Phase to address:** P-FW (pin map before wiring), P-INT (check against printed mounts).

---

### Pitfall 5: Driving LEDs wrong (dim, burned GPIO, shared resistors, 3.3 V vs 5 V logic)

**What goes wrong:**
- **White and blue LEDs on a 3.3 V GPIO with a 220-330 ohm resistor:** forward voltage is about 3.0-3.2 V, so current is about 0-1 mA and the LED looks off or barely on. Red/yellow/green (about 2 V) work fine. The mismatch is only discovered when the white LEDs go into the maqueta.
- **Overcurrent:** ESP32 GPIO are rated for tens of mA absolute maximum and designed for about 10-20 mA per pin comfortably, with a lower total for the whole chip. Wiring three or four LEDs per room directly in parallel from one GPIO exceeds this. It may "work" for days, then the pin degrades or the chip browns out.
- **One resistor shared by parallel LEDs** gives uneven brightness, and one LED's failure changes the others.
- **5 V sensors and logic:** inputs on the ESP32 tolerate 3.3 V (about 3.6 V max). A 5 V output (HC-SR04 Echo, some MQ/analog gas module outputs, many 5 V relay boards' feedback, DHT on 5 V) can damage a pin. HC-SR501 PIR is powered with 5 V from `VIN` but its output is 3.3 V, which is fine. Do not power an LDR divider from 5 V and read it on an ADC pin.
- **WS2812/NeoPixel strips:** data line at 3.3 V into a 5 V-powered strip is marginal. They often work on the bench and flicker in the house. If used, use a level shifter (74HCT125/AHCT) or power the strip at a lower voltage.

**Why it happens:**
Arduino tutorials assume 5 V logic, and LED examples ignore Vf of white/blue LEDs.

**How to avoid:**
- Default design: each room's LEDs are switched by a transistor (NPN such as 2N2222/BC337 with about 1 k ohm base resistor, or a logic-level MOSFET such as IRLZ44N/2N7000) or a ULN2003 array, powered from the 5 V rail, with one current-limiting resistor per LED (or per LED group sized for that group). The GPIO then only supplies a couple of mA. This costs about 15 minutes of wiring and removes the whole class of problem. If the LEDs are red/green and only one per room, a direct GPIO with 220 ohm is acceptable.
- Compute the resistor from the real LED color: R = (Vsupply - Vf) / I. Test one of each LED color on the breadboard in P-FW before ordering or printing holes.
- Level-shift or divide any 5 V signal (two-resistor divider, 10 k / 20 k, is enough for slow signals). Read the part's datasheet for "output voltage".
- Common ground between ESP32, LED supply and all sensors.

**Warning signs:**
LED barely visible in a lit room; ESP32 resets when more than one light turns on; GPIO or regulator warm to touch; sensor value saturates at 3.3 V; ESP32 USB port or laptop reports overcurrent.

**Phase to address:** P-FW (circuit design and breadboard test), P-INT.

---

### Pitfall 6: Power problems that look like software bugs (brownouts, USB cable, PIR noise, transport)

**What goes wrong:**
- Wi-Fi transmit bursts draw several hundred mA. A cheap USB cable, a laptop port, an unpowered hub or a power bank with auto-shutoff on low current causes `Brownout detector was triggered` reboots or random Wi-Fi disconnects. Power banks with auto-off on small loads can shut off minutes into the defense.
- HC-SR501 PIR powered from the same noisy 5 V rail as the ESP32 produces false triggers whenever Wi-Fi bursts or LEDs switch. Reports show an RC filter or separate decoupling on the PIR supply fixes it (MEDIUM; mechanism is supply disturbance, not RF).
- A stranger shows up after transport: Dupont wires work loose, pin headers pop out of the breadboard, hot glue lets go. A maqueta carried to the university is far more likely to be broken on arrival than at home.
- Printed cases can block USB access, so reflashing the firmware on defense day requires disassembly.

**Why it happens:**
Bench tests use a good laptop USB port and short cable; the final setup uses long wires, more loads and a different power source.

**How to avoid:**
- Use a 5 V 2 A wall adapter (or a power bank that does not auto-shutoff) with a short, known-good data-capable cable for the final run. Test the full system on that supply, not the laptop port, in P-INT.
- Add a 100-470 uF capacitor across 5 V/GND near the ESP32 and a small RC filter/decoupling cap at the PIR supply. Keep LED current return paths separate from the sensor ground where possible.
- Move from breadboard to something durable if time allows (perfboard/soldered, screw terminals, or at least hot-glued Dupont shells). Label each wire with tape.
- Design the base with a USB cable exit and access to the EN/reset and BOOT buttons.
- Defense kit: spare jumper wires, spare USB cable, spare ESP32 flashed with the same firmware (if available), hot glue gun or tape, small screwdriver, extension cord, power adapter.

**Warning signs:**
Serial shows `Brownout detector was triggered`; rare random reboots; PIR "detects" when nobody is near, especially when a light switches; behavior changes when the USB cable is swapped.

**Phase to address:** P-FW (decoupling on the breadboard), P-INT (final power test), P-DEF (transport kit and re-test after moving).

---

### Pitfall 7: Thresholds calibrated at home fail in the classroom (LDR, PIR scale, light feedback, no-change demo)

**What goes wrong:**
- **LDR:** classroom has bright fluorescent/LED panels, projector spill and windows; a threshold tuned in a dim bedroom never triggers "dark". The ESP32 ADC is also non-linear and noisy (and saturates near the top at the default attenuation). The Auto light-sensing rule never changes anything on stage.
- **Self-illumination loop:** the maqueta's own LEDs shine on the LDR. Light on, reading goes up, rule turns the light off, reading drops, light on. Result: flicker.
- **PIR in a scale model:** a PIR sees the whole room, not "a tiny person in a tiny room". The presenter walking by or a hand near the maqueta triggers every PIR. The detection zone is meaningless at 1:50 scale. Also, a closed 3D-printed box blocks IR; the lens needs an open window. Warm-up (30-60 s after power-up) outputs random highs, and the delay and sensitivity potentiometers (default or maxed-out hold time of seconds to minutes) make the light stay on long after the motion. (MEDIUM)
- **DHT temperature** changes slowly; there is nothing to trigger a temperature rule in a cool room in a 5-minute defense.
- A demo where "nothing visibly happens" because the thresholds were never inside the achievable range.

**Why it happens:**
Absolute thresholds are tuned in one environment. Hysteresis and minimum on-time are skipped to save time.

**How to avoid:**
- **Hysteresis and timers:** every rule uses two thresholds (on at X, off at X + margin) or an on/off delay, plus a minimum dwell time (for example 2-5 s) before changing state. Smooth analog values with an average of 8-16 samples or exponential moving average. Make the PIR a "hold light for N seconds after last motion" rule, with a startup lockout of 60 s.
- **Shield and isolate:** put the LDR in a small black tube or recess facing away from the maqueta LEDs, aimed at the room light (or use an externally-placed "daylight" LDR); aperture the PIR with a short tube to narrow its view, or plan to demo it with a hand wave at 10-20 cm.
- **Design the demo gestures first:** cover the LDR with a hand/cup (darkness), uncover (light); wave a hand over the PIR; warm the DHT with a finger or a warm cup. Practice those exact gestures.
- **Make the threshold the demo:** the app's editable thresholds are the on-stage escape hatch. Live raw readings are visible on the dashboard, and an app button "Calibrar ahora" stores the current reading as the baseline ("hoy este es el nivel de luz de la sala"), so retuning takes 10 seconds. Prefer thresholds relative to baseline over absolute.
- **Calibrate on site:** arrive 30-45 minutes early. Do a full test (every sensor, every room, Auto and Manual) in the room's lighting, with the projector on, before the audience arrives. Record the final calibrated values in the notes.
- Document the calibration procedure and ranges in "Pruebas" and "Limitaciones" (honest limitation: lighting-dependent).

**Warning signs:**
Raw LDR value barely changes between covered and uncovered; value pinned at max (saturated); lights chatter at the threshold; PIR triggers constantly or stays on for minutes; PIR reads high during the first minute after power-up.

**Phase to address:** P-FW (hysteresis and filtering), P-UI (calibrate button, live raw values), P-DEF (on-site calibration and rehearsed gestures).

---

### Pitfall 8: MicroPython memory, blocking calls, socket leaks and watchdog misuse

**What goes wrong:**
- **Memory fragmentation and `MemoryError`:** ESP32 without PSRAM has roughly 100 KB of usable heap after Wi-Fi. String building in loops, large JSON bodies, reading entire responses, or serving HTML from the ESP32 fragments the heap. It runs for 10 minutes to a few hours, then dies with `MemoryError` or `OSError: [Errno 12] ENOMEM`.
- **Socket leaks:** lwIP has a small fixed number of sockets. A `requests.get/post` whose response is not closed (especially on exceptions) leaks one socket per cycle. After several dozen cycles, all networking fails while the main loop keeps running. (HIGH)
- **Blocking forever:** sockets default to blocking with no timeout; `getaddrinfo` DNS resolution can hang; `wlan.connect()` loops without sleep or deadline. One hung `POST` freezes the whole loop, so the lights stop responding to sensors, which defeats the requirement that the ESP32 keeps working if the backend drops. (HIGH)
- **Watchdog traps:** `machine.WDT` on ESP32 cannot be stopped once started. If it is enabled during development, the board resets while you are typing at the REPL, or reboots in a loop with a bug in `main.py` so that `mpremote` cannot reconnect. Conversely, WDT timeout shorter than the longest blocking call causes a reset loop.
- **Reconnect handling:** calling `wlan.connect()` repeatedly while already connecting yields `Wifi Internal State Error`; `isconnected()` can say True on a stale link. A half-open TCP connection after a hotspot flap raises `ETIMEDOUT`/`ECONNRESET`/numeric codes 118-119 that are transient and must not crash the loop. (MEDIUM)
- **Uncaught exception ends `main.py`:** the board then sits idle at the REPL and no lights react.

**Why it happens:**
CPython habits (unbounded strings, no timeouts, exceptions that "shouldn't happen") applied to a 100 KB heap.

**How to avoid:**
- Structure: a single non-blocking main loop using `time.ticks_ms()` / `ticks_diff()`. Local control (read sensors, apply rules, drive lights, feed the watchdog) always runs first, every cycle. Network I/O is a short step with hard deadlines and runs every N seconds. The loop never waits on the network.
- All sockets with `settimeout(2-3)`. Use IP literals, never DNS. Wrap every network step in `try/except OSError` with `finally: resp.close()` or `sock.close()`. Verify whether the installed `requests` supports a timeout parameter; if not, use a tiny raw-socket HTTP helper.
- Keep payloads under 1 KB; send compact JSON; the device never renders HTML. Call `gc.collect()` once per cycle and include `gc.mem_free()` in the heartbeat for visibility.
- Reconnect state machine: if disconnected, call `connect()` once, then wait with a deadline (with `time.sleep_ms(200)` plus watchdog feed in the wait loop). After 30-60 s fail, `disconnect()`, `active(False)`, short wait, `active(True)`, retry. After repeated failures with no recovery, `machine.reset()`. Keep applying the last-known rules throughout.
- Watchdog only in a "release" mode: start it after a 5 s boot window in which a held pin or a `DEBUG` file skips it, so the REPL stays usable. Timeout (for example 20-30 s) greater than the worst blocking path. Wrap `main()` in `try/except` that logs and calls `machine.reset()`.
- `wlan.config(pm=network.WLAN.PM_NONE)` to reduce Wi-Fi power-save latency on command reception.
- **Soak test:** leave it running for at least 2-3 hours (ideally overnight) before the end, including a deliberate hotspot toggle and backend restart.

**Warning signs:**
`gc.mem_free()` steadily falling; works for N minutes then all requests fail but local LEDs still work (socket leak); lights freeze while serial shows a stuck request; board resets every 20-30 s (watchdog too short); cannot connect with `mpremote` (boot-loop).

**Phase to address:** P-FW (structure, timeouts, reconnect, watchdog policy), P-INT (soak test).

---

### Pitfall 9: The print is the critical path and the model is "house sized"

**What goes wrong:**
- A one-piece house of roughly 20 x 20 x 15 cm takes tens of hours on a hobby printer at 0.2 mm, longer than the whole week's slack, and a failure at hour 30 destroys the schedule. A house larger than the bed cannot be printed at all. (Bambu Studio is installed on this Mac, which suggests access to a Bambu-class printer, but the printer model, bed size, and filament are unconfirmed.)
- Large flat parts (floor, roof) warp and lift on PLA without a brim or enclosure.
- OpenSCAD is not installed on this machine, and rendering complex boolean models with the older CGAL engine can take many minutes. STL manifold errors surface only in the slicer. Preview is not the same as render.
- The model ships before an actual print test; the first fit check happens when everything is printed.
- Parametric design is changed late (the sensor list arrives), so the model must be reprinted.

**Why it happens:**
The model is designed as a beautiful house instead of as a set of printable, replaceable parts under a time budget.

**How to avoid:**
- **Day 0-1:** confirm printer, bed size, filament color and the real availability window. Send a short test print (the "coupon", see Pitfall 11) first, then start the main print as soon as the model is sound. Everything else runs in parallel on the breadboard.
- **Modular design:** a base plate (with hollow cable cavity) + individual room modules (walls + ceiling per room) that snap/screw onto the base + a roof in 2-4 pieces. Each part fits the bed with a margin and prints in under about 4-6 hours, which also makes failures cheap. Print the most important rooms first; if only some rooms print, the demo still works. Parts must be designed with the build volume and flat-face-down orientation in mind (no supports where avoidable).
- Slicing for speed: 0.28 mm layers on non-visible parts, 2 perimeters, 10-15% infill, 0.4 mm nozzle; a brim on large flat parts. Give the printer the correct estimate by slicing every part and writing down the hours before committing.
- **Design the maqueta as small as practical** (a 1:100-style scale with 2-4 rooms) rather than a detailed house. The assignment grades function, not architecture.
- Install OpenSCAD (and prefer a build with the Manifold backend for fast rendering); render to STL with the CLI, open every STL in the slicer, and check for manifold errors and unsupported overhangs before printing.
- **Fallback plan (decide by Day 2 at the latest):** cardboard/foam-board/MDF maqueta with the same room layout, LED positions and cable routing so firmware and app do not change. Also keep a university makerspace or print service as plan C if the home printer is unavailable; their lead time is typically 1-3 days. Document in the report that the 3D model (STL) exists even if the printed version differs.
- Freeze the sensor list and rooms before the model is final. Keep sensor mount slots generic (a standard 2.54 mm header pocket, a 5 mm LED hole, a 25 x 15 mm module bay) so late sensor changes do not force reprints.

**Warning signs:**
Estimated time over 12 hours for any single piece; no printer slot confirmed by Day 1; no test print by Day 2; STL "non-manifold edges" warning in the slicer; model parameters changing every few hours.

**Phase to address:** P-FAB (start Day 0), decision point on fallback on Day 2.

---

### Pitfall 10: No plan if a print fails or no printer is available

**What goes wrong:**
A print fails (adhesion, clogged nozzle, power cut, filament runs out), or the printer is occupied or unavailable, and there is nothing to mount the electronics on, so the project has no maqueta on the defense day. This is the single largest "can't recover" risk for the schedule.

**Why it happens:**
The print is assumed to work the first time and is started late.

**How to avoid:**
- Print early and in small parts (Pitfall 9). Keep a hard rule: no new print job may start after Day 4 (leaving Day 5-6 to assemble and rehearse).
- The cardboard/foam-board fallback must be buildable in one afternoon from the same dimensions. Decide in advance who/what the fallback uses (cutting mat, hot glue, black paper for light blocking).
- Keep the breadboard rig always fully working with LEDs on a plain base. If the house is lost, the defense can still show function on that rig plus the STL render and print photos.
- Photograph each print stage (even failed ones) for the documentation. Failure analysis is a legitimate "Resultados"/"Limitaciones" item.

**Warning signs:**
Nothing printed by Day 2; the printer owner changes plans; a single failed first layer is repeated for hours.

**Phase to address:** P-FAB, P-INT.

---

### Pitfall 11: Printed mounts do not fit (tolerances), light bleeds between rooms, and cables have nowhere to go

**What goes wrong:**
- **Tolerances:** FDM holes print 0.2-0.4 mm undersize; the first layers are slightly wider (elephant's foot). A 5 mm LED does not enter a 5.0 mm hole; the PIR board or DHT module does not fit its pocket; snap-fits break or are too loose. Press fits designed at nominal size fail.
- **Light bleeding:** white or natural PLA is translucent at 1.2-2 mm walls, so LED light shines through the wall into the neighboring room. All rooms glow when one LED is on, which looks like a bug in front of the teacher. Thin internal partitions are the worst offenders.
- **Cables:** wires and connectors do not fit through slots sized for the bare wire, so the shell connector of a Dupont (about 8-10 mm) cannot pass. No cavity is provided for the ESP32, transistors and the breadboard, so wires get squeezed and pulled loose.
- **PIR and LDR need optical access:** closed pockets block IR/visible light.

**Why it happens:**
The model is designed to nominal CAD dimensions without a physical test, and cable paths are an afterthought.

**How to avoid:**
- Use named tolerance parameters in OpenSCAD (`tol = 0.25`; `led_d = 5 + 2*tol`) and a single "calibration coupon" print (about 20-30 minutes) containing one test pocket for each mount: 5 mm LED, 3 mm LED if used, PIR module, DHT module, LDR, M3 screw holes, and a snap-fit tab at three tolerances (0.15, 0.25, 0.35). Print it before the full model. Confirm the real module dimensions with calipers; do not trust catalog numbers (HC-SR501 PCB approx 32 x 24 mm with a 23 mm dome, DHT22 body about 15 x 25 mm; verify).
- **Light isolation:** walls between rooms at 2.0-2.4 mm minimum, printed in an opaque dark filament (black/dark gray) or painted/lined on the inside (matte black paint, aluminum foil, black card). Put LEDs in a small hooded cavity with a diffuser (thin white sheet or frosted tape) and a lip so light exits only into its room. Rooms should have ceilings and overlap joints rather than butt joints.
- **Cable routing:** each room has a wire passage at least 8-10 mm wide (to fit a connector), leading to a hollow floor or base cavity with a removable bottom plate. The ESP32 board and wiring live in that cavity with USB cable exit and access to buttons. Use thin 26-28 AWG wire for LEDs. Add strain-relief hooks or zip-tie anchors. Design a "service" access (screws, not glue).
- Test LEDs, wiring and sensors on each room module before gluing or assembling the whole house.

**Warning signs:**
LED needs to be forced into its hole; light visible through neighbouring walls with the room lights dimmed; wires pinched when the base lid is closed; cannot remove the ESP32 without breaking something.

**Phase to address:** P-FAB (tolerance coupon first), P-INT.

---

### Pitfall 12: Stale or conflicting state between ESP32, backend and UI (Auto/Manual races)

**What goes wrong:**
- **UI shows a stale state:** after the ESP32 reconnects (or never connected), the dashboard keeps showing the last reading as if it were live. Switching the hotspot off shows "all green" for minutes.
- **UI and device disagree:** the UI shows "Manual: ON" because that is what was requested, but the device never received the command, or the device is in Auto and ignored it. Commands implemented as "toggle" duplicate or vanish on retries.
- **Two decision-makers:** both the backend and the ESP32 evaluate Auto rules and send commands. They fight, causing flicker, and the ESP32 acts differently offline vs online.
- **Mode switch races:** Manual to Auto while a manual command is in flight; threshold edited while the device holds the old config; two browser tabs write different values.
- **Config lost on reboot:** the ESP32 restarts and has no rules until the next successful sync, so the house goes dark during a reboot.

**Why it happens:**
"Send command, assume it worked" thinking without an acknowledgment, versioning, or a single authority.

**How to avoid:**
- **One authority per decision:** the ESP32 evaluates Auto rules locally (this also satisfies "keeps applying last-known rules offline"). The backend stores desired configuration and records events; it only evaluates rules itself for alerts.
- **Desired vs reported state:** the backend stores `desired` (mode, thresholds, manual state, `config_version`) and the latest `reported` (state actually applied, version applied, timestamp). The UI shows reported state, with a "pendiente" badge while `desired != reported`.
- **Idempotent, absolute commands:** "room 2 manual = ON, version 17", never "toggle". The device polls `GET /api/device/sync?v=<applied_version>` every 1-2 s and applies the full latest config. On boot/reconnect it always pulls the full config; it also persists the last config to flash (`config.json`, written only when it changes, to protect flash) so it boots with sane rules.
- **Defined precedence:** manual commands only take effect in Manual mode. Switching to Auto triggers immediate re-evaluation on the device. A manual command received while in Auto is ignored and surfaced in the UI.
- **Liveness:** the device sends a heartbeat every few seconds; the backend marks it "Desconectado" after about 3 missed beats. Every card shows "hace N s" and greys out when stale. Never display a value without its age.
- **Server-side timestamps:** the ESP32 has no real-time clock (time starts at 2000-01-01 after boot; NTP depends on internet). Stamp readings with the server's receive time; store UTC and render local time.
- Use simple polling (1-2 s) for the browser too, or Server-Sent Events. Avoid WebSockets unless there is spare time, since reconnects on laptop sleep are another failure mode.

**Warning signs:**
Value on screen never changes after unplugging the ESP32; clicking a switch and nothing happens but UI toggles anyway; lights flicker when the dashboard is open; ESP32 lights go dark after a reset; times in the DB are 2000-01-01 or off by hours.

**Phase to address:** P-BE (desired/reported model, versioned sync API), P-FW (local evaluation, persisted config), P-UI (age and pending indicators).

---

### Pitfall 13: Database growth, locks, and alert storms from a high sample rate

**What goes wrong:**
- **Unbounded readings:** 1 reading per second per sensor per room is 86,400 rows per sensor per day; with 8 sensors that is about 700k rows per day. Charts and reports that `SELECT *` over history become slow, the UI hangs, and the exported report is huge.
- **Live values read from the history table** (`ORDER BY ts DESC LIMIT 1` without an index) rather than a latest-state row.
- **SQLite locking:** writes from the device API and reads from dashboard polling concurrently raise `database is locked`, or `ProgrammingError: SQLite objects created in a thread` with threaded servers.
- **Alert storms:** an alert is created on every reading above the threshold, producing hundreds of identical alerts; the alert list is useless and acknowledgement is impossible.
- **Empty reports at the defense:** reports and charts built on a fresh database look broken because there is no history. Conversely, silently fabricating or back-filling data would compromise academic integrity.

**Why it happens:**
The sample rate is chosen for responsiveness and reused for storage.

**How to avoid:**
- **Separate responsiveness from retention:** the live path uses a `latest_state` row per sensor (upsert, cheap) and the UI polls it. The history table gets a row every 5-10 s, or only on a change greater than a deadband plus a periodic heartbeat row. Estimated size is then in the tens of thousands of rows per day, which is trivial.
- Index `(sensor_id, ts)`. Charts query time-bucketed aggregates (avg/min/max per minute) and a hard `LIMIT` or time window (last 15 minutes / 1 h / 24 h), never raw dumps.
- SQLite in WAL mode with short transactions, one writer path, `check_same_thread=False` handled safely (or use SQLAlchemy sessions per request). Keep PostgreSQL as an option only if setup time is free, since SQLite is the safe laptop-only choice.
- **Alert dedupe:** one open alert per `(room, sensor, rule)`; do not create another until it is cleared or acknowledged; add a cooldown (for example 60 s). Alert rows store the triggering value, threshold and a timestamp for the evidence table.
- **Report data:** run the full system for real for several hours before the defense, ideally across scenarios (lights on/off, alerts raised and acknowledged), and keep a backup copy of that DB (`cp casa.db casa.backup.db`) that can be restored before the defense. If any simulated data is used for demonstrating charts, label it as simulated in the app and in the report.

**Warning signs:**
DB file passes tens of MB in a day; chart page takes several seconds; alert list with more than a few dozen identical items; sporadic 500 errors on the dashboard under write load; `database is locked` in logs.

**Phase to address:** P-BE (schema, latest_state/history split, WAL), P-UI (aggregated charts, alert dedupe), P-DEF (soak data, backup DB).

---

### Pitfall 14: Dashboard depends on the internet or breaks on a projector and on the phone

**What goes wrong:**
Chart libraries, CSS frameworks or fonts loaded from CDNs (Chart.js, Tailwind CDN, Bootstrap, Google Fonts) fail to load when the laptop's network path is the hotspot with no data, a captive proxy, or a flaky connection. The page renders as raw HTML on stage. The hotspot passes through the phone's cellular data, so it may "work at home" and not in the room. Spanish characters (á, é, ñ, ¿) appear garbled when `charset` is not UTF-8. The layout is unreadable at projector resolution.

**Why it happens:**
CDN links are the fastest way to prototype, and the developer always has internet.

**How to avoid:**
- Vendor all static assets (JS, CSS, fonts, icons) into the repo and serve them locally. Test by turning the laptop's internet off (or using a hotspot with data off) and loading the dashboard.
- `<meta charset="utf-8">` and `lang="es"`. Large fonts and high contrast for the projector; test at 1280x720.
- Test the dashboard from the phone browser on the same hotspot (responsive requirement), and from the laptop.
- Keep the app browser tab on the foreground and disable background throttling by not minimizing it. Pre-login before the audience arrives, and keep the session from expiring during the defense (long session lifetime).

**Warning signs:**
Unstyled page with Wi-Fi off; console errors for failed external requests; accent characters appear as `Ã©`.

**Phase to address:** P-UI, P-DEF.

---

### Pitfall 15: Required academic evidence and documentation cannot be produced at the last minute

**What goes wrong:**
- Test evidence (registro de datos, sensores, conexión a BD, reportes, alertas, maqueta) must be real executed tests with timestamps, results and screenshots. Written the night before, the tests are invented, inconsistent with the app, and impossible to substantiate under questioning.
- Documentation describes the planned system rather than the built one (different sensors, pins, screens, DB tables), so the connection diagram, DB model and screenshots contradict the demo.
- REQ/NREQ list is not traceable: no mapping from requirement to test to result, so the evaluator cannot see the grading criteria are covered.
- Photos of the maqueta and wiring need the physical object in good light; the user provides them, and they cannot be generated later.
- The bibliography contains citations that were never consulted, or invented/AI-hallucinated URLs. The 16-section template includes personal items that only the user can provide: institution name and logo, course, matrícula, teacher name, delivery date, personal conclusions.
- The requirement set in `Proyecto Integrador.pdf` (formatting, length, file naming, delivery format, rubric weights, defense duration) may include constraints that this planning did not capture, and the PDF is not in the repository.
- The student cannot answer technical questions about code and design that Claude generated, and the defense is oral. Course policy on AI-assisted work is unknown.
- Wi-Fi password or tokens visible in code screenshots included in the report.

**Why it happens:**
Documentation is treated as the last task, after the code "works". A solo developer's time collapses in the final 24 hours.

**How to avoid:**
- **Create a test-case template on Day 1** (ID, requirement, objective, steps, expected result, actual result, evidence file name, pass/fail, date). Every phase adds rows while it is fresh, and each row has a screenshot or a recorded data excerpt saved to `evidence/` with a numbered name. The evidence list in the plan follows the six categories the assignment names.
- Keep one traceability table: REQ-ID, feature, test ID, evidence file. The "Pruebas" section is generated from it.
- Draft documentation in parallel with the build, section by section, updating diagrams (connection, DB model, system flow) from the real code at the end of each phase; use generated artifacts (export the DB schema, print the actual pin map from `pins.py`) so diagrams cannot drift.
- Put a single "Datos del usuario" checklist (institution, logo, course, matrícula, teacher, date, photos, conclusions) at the top of the docs plan and ask for it by Day 2. Mark every placeholder with a unique token such as `[[PENDIENTE: ...]]` and grep for it before delivery.
- Verify every bibliography entry resolves and was actually used; cite official docs (MicroPython, Espressif, OpenSCAD, Flask/FastAPI docs).
- Read `Proyecto Integrador.pdf` for the rubric, format, page limits and defense duration in the very first planning step, and turn each rubric line into an acceptance criterion.
- **Defense readiness:** spend about 2 hours walking through the final code, architecture diagram and data flow with the student and prepare a list of likely questions in Spanish (why MicroPython, how Auto works, what happens if Wi-Fi drops, why these thresholds, how alerts are generated, how data is stored). Check the course policy on AI assistance and disclose if required.
- Redact credentials in every screenshot.

**Warning signs:**
Test table still empty on Day 4; screens in the documentation do not match the app; placeholders remain in the docs; the student has not opened the firmware in two days.

**Phase to address:** P-DOC (from Day 1, continuous), P-DEF (rehearsal and Q&A).

---

### Pitfall 16: Live demo without a script, a backup, or a fallback

**What goes wrong:**
On the day: the classroom hotspot signal is poor, the phone gets a call and drops the hotspot, a USB cable is forgotten, the laptop updates or sleeps, an exception appears on the first button click. With no recording and no rehearsed fallback, one failure ends the demonstration.

**Why it happens:**
The demo is assumed to be "just run it".

**How to avoid:**
- **Written demo script** with a fixed order (about 5-7 minutes): power on, show dashboard, trigger sensor A in room 1 (light changes, dashboard updates), trigger sensor B, switch a room to Manual in the app (lights obey), edit a threshold and repeat, show an alert and acknowledge it, open reports/history. Rehearse it at least three times end to end, including once with a stopwatch.
- **Boot order checklist:** hotspot on (verified settings), laptop joined to hotspot, laptop IP noted, server started, URL opened, then ESP32 powered. Also a "kill and recover" test: stop the server, restart, confirm the ESP32 reconnects with no reflash; toggle the hotspot, confirm it reconnects.
- **Backup artifacts:** a screen-recorded video of the complete working demo made the day before, screenshots of each step, a backed-up database, and the whole project on a USB drive and in a cloud copy. Do not use a cloud-hosted fallback as the primary.
- **Do not change anything after the final rehearsal** (OS updates off, no last-minute refactors). Freeze the code at a tagged version.
- Phone: Do-Not-Disturb with the hotspot staying on, plugged into power, the data plan checked.
- Offline-first of the maqueta: even if the app breaks, the lights still respond to sensors on the ESP32 alone (Pitfall 8). This is the safety net and a talking point.

**Warning signs:**
No recording exists the day before; the demo has only ever been run at home; the demo order is "improvised".

**Phase to address:** P-DEF.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Hardcode Wi-Fi SSID/password and laptop IP in `main.py` | Faster first run | Reflash required whenever the hotspot or IP changes; credentials leak into screenshots | Never. Use `config.json` on the device from the start |
| Toggle-style commands from the UI | Simple API | Lost and duplicated toggles leave UI and lights disagreeing | Never. Use absolute `desired` state with a version |
| Both backend and ESP32 evaluate Auto rules | Backend code is easier to iterate | Two authorities fight; offline behavior differs | Never. Device decides; backend only records and alerts |
| Store every reading at the sample rate | No design needed | DB growth, slow charts, huge reports | Only in the first debugging hour, behind a flag |
| CDN-hosted JS/CSS | Fast prototyping | Page fails on stage without internet | Only during development; vendor before P-INT |
| Float-free breadboard wiring in the final maqueta | Saves hours | Disconnects after transport | Acceptable only if jumper shells are hot-glued and there is a spare kit |
| Skip hysteresis/min-on-time | Rules are three lines | Flicker, which looks like a bug | Never |
| Skip tests-as-you-go, write test table at the end | More coding time now | Invented or unprovable evidence, rushed all-nighter | Never |
| One monolithic OpenSCAD house | Looks complete | One failure kills the whole print | Never. Modular rooms |
| Single `main.py` with everything | Fast | Cannot run parts independently; hard to debug under the watchdog | Acceptable if split into `config`, `net`, `sensors`, `rules`, `main` within the first day |
| Plaintext passwords or default admin account | Quick login | Evaluators check this; embarrassing in a security question | Never. Hash passwords |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| ESP32 to backend (HTTP) | Using HTTPS or large responses on the device | Plain HTTP on the private hotspot, small JSON, IP literal, 2-3 s socket timeout |
| ESP32 to backend (addressing) | Hardcoded laptop IP | Editable `config.json` plus optional UDP-broadcast discovery; backend prints its URLs at startup |
| ESP32 to backend (auth) | Open ingestion endpoint | Shared device token in a header, rejected if missing (cheap and answerable in the defense) |
| Backend to browser | Polling the history table for the live value | Poll `latest_state`; use history only for charts |
| Backend to browser (offline) | CDN assets | Vendored static assets |
| Laptop network | Server on `127.0.0.1` or port 5000 | Bind `0.0.0.0`, port 8000 or 5001; allow in the macOS firewall; test from the phone |
| Phone hotspot | Default names and band | ASCII SSID, WPA2, 2.4 GHz / Maximize Compatibility, plugged in, auto-off disabled |
| Time | Device clock used for timestamps | Server receive time in UTC, convert for display |
| Wi-Fi reconnect | Calling `connect()` in a tight loop | Single connect, deadline, backoff, full radio restart, then reset |
| 3D print to electronics | Final dimensions assumed from catalog | Calipers plus a coupon print |
| OpenSCAD to slicer | Trusting the preview | Render to STL, open in the slicer, check manifold and print estimates |
| Python version | Python 3.14 is very new, so some wheels may be missing | Check that all dependencies install; use a pinned 3.12/3.13 venv if not |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| High sample-rate storage | Slow charts, big DB | Latest-state upsert; history every 5-10 s or on-change | About 1 Hz x 8 sensors (700k rows/day) |
| `SELECT *` for reports | Browser freezes on the report page | Time-bucket aggregation, time window, `LIMIT` | Tens of thousands of rows |
| Missing index on `(sensor_id, ts)` | Dashboard latency grows over time | Index at schema creation | A few hundred thousand rows |
| Heap fragmentation on the ESP32 | `MemoryError` after minutes/hours | Small payloads, `gc.collect()` per loop, no string concatenation in loops | After tens of minutes to a few hours |
| Socket leak | Network dies, local control survives | Always close sockets and responses in `finally` | After tens to hundreds of requests |
| Poll storm | Laptop CPU/Wi-Fi saturated, hotspot lag | ESP32 sync every 1-2 s; browser every 1-2 s; one connection per cycle | Several browser tabs plus slow hotspot |
| Blocking read (DHT, long requests) | Lights respond late | DHT no faster than every 2 s (DHT11 1 s), ticks-based scheduling, short socket timeouts | Any time |
| Alert storm | Thousands of alert rows | One open alert per rule plus cooldown | First crossing of a threshold held for minutes |
| DHT read errors | `OSError: [Errno 116] ETIMEDOUT`, bad checksum | Wrap `measure()` in `try/except`, reuse last good value, mark "sensor error" in the UI, read at 2 s or slower, check 3.3 V power and pull-up on bare sensors | Constantly if wiring or timing is wrong |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Flask/Werkzeug debug mode with `0.0.0.0` | Remote code execution from any hotspot client (Medium) | `debug=False` for the defense; debug only on `127.0.0.1` |
| Passwords stored in plaintext or weak hash | Fails an obvious security question (High for grading) | `werkzeug.security` / argon2 / bcrypt; no default shared admin in the repo |
| Wi-Fi password and device token committed or screenshotted | Credential leak in evidence and documentation (Medium) | `config.json` in `.gitignore`, provide `config.example.json`, redact screenshots |
| Open device API | Anyone on the hotspot can toggle lights or inject data (Low in the demo, but easy to prevent) | Device token header; validate JSON ranges |
| No input validation on thresholds | Nonsense values (negative, out of range) break rules | Server-side validation and clamps; the device also clamps |
| Session secret hardcoded and shared | Session forgery (Low) | Read from env or a gitignored file |
| Registration open to anyone | Unneeded user growth (Low) | Acceptable for the assignment; document it |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Value shown without age | Audience believes a stale value is live | "hace 3 s" on each card; grey out when offline |
| UI toggles optimistically | UI and lights disagree | Show "pendiente" until the device confirms |
| Auto and Manual indistinguishable | Teacher can't tell why a light did not obey | Clear per-room mode badge; disable manual switch in Auto (or explain) |
| Threshold editor with no live value | User cannot pick a sensible number | Show current reading next to the input and a "Calibrar ahora" action |
| Alerts without context | Evaluators cannot tell what triggered it | Room, sensor, value, threshold, time, status, acknowledge button |
| Charts of raw noisy data | Looks broken | Smoothed series and time window selector |
| Tiny text on projector | Audience cannot read | Large type, high contrast, 1280x720 test |
| UI in English or mixed language | Mismatch with Spanish audience | All labels, errors and alerts in Spanish; UTF-8 |

## "Looks Done But Isn't" Checklist

- [ ] **Wi-Fi:** works on the home router -- verify on the phone hotspot with the exact phone, SSID and settings, with the firewall on, from a cold boot.
- [ ] **Offline behavior:** "keeps rules if backend drops" -- verify by killing the server and by turning off the hotspot during a sensor change; lights must still respond and the device must reconnect on its own.
- [ ] **Reboot behavior:** device restarts mid-demo -- verify the lights resume with the saved config before the first successful sync.
- [ ] **Analog input:** LDR reads fine on the bench -- verify the pin is on ADC1 and the reading still varies with Wi-Fi connected.
- [ ] **PIR:** triggers -- verify the 60 s warm-up lockout, the hold time pot, the repeat-trigger jumper, and behavior near the presenter.
- [ ] **LEDs:** all light up -- verify each color at final brightness in classroom light and with GPIO current in budget.
- [ ] **Light isolation:** one room on -- verify no visible glow through neighboring walls with room lights dimmed.
- [ ] **Print fit:** parts print -- verify every sensor and LED seats without force, and the bottom lid closes with all cables inside.
- [ ] **Auto/Manual:** buttons work -- verify mode switching in both directions during an in-flight command and with two browser tabs.
- [ ] **Alerts:** alert appears -- verify only one per episode, acknowledgement persists, and it appears in the evidence table.
- [ ] **Reports/charts:** render -- verify with several hours of real data and the offline (no CDN) assets.
- [ ] **Timestamps:** shown -- verify they are server time, not 2000-01-01, and correct for local time.
- [ ] **Auth:** login works -- verify hashed passwords and logout; session survives the whole demo.
- [ ] **Soak:** runs -- verify at least 2-3 hours without a restart, memory flat, no socket errors.
- [ ] **Transport:** works at home -- verify again after carrying it in a bag/car, on the defense power adapter.
- [ ] **On-site:** works at home -- verify in the classroom 30+ minutes before the defense, in its lighting, with the projector.
- [ ] **Documentation:** sections written -- verify no placeholders remain, diagrams match the built system, bibliography entries resolve, REQ to test to evidence table is complete.
- [ ] **Evidence:** screenshots exist -- verify filenames match the test table and no credentials are visible.
- [ ] **Backup:** a recorded demo video, DB backup and code copy exist on two devices.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| ESP32 cannot see the hotspot | LOW | Toggle Maximize Compatibility; set Android to 2.4 GHz; rename to ASCII; switch to the second phone from the known-network list |
| Client isolation blocks the laptop | MEDIUM | Use the other OS hotspot, a travel router, or (last resort) run the ESP32 in AP mode and join the laptop to it |
| Laptop IP changed | LOW | Read the new URL from the server banner, `mpremote cp config.json :`, reset (or let discovery handle it) |
| macOS firewall blocks | LOW | Allow the Python binary, or disable the firewall for the demo |
| Wrong analog pin (ADC2) | LOW | Move the wire to a 32-39 pin and edit `pins.py` |
| LEDs dim or GPIO overstressed | LOW-MEDIUM | Swap resistors for transistor drivers; test with a single room |
| Print fails | MEDIUM-HIGH | Reprint only the failed module; if past Day 4, switch to the cardboard/foam-board fallback with the same layout |
| Light bleeding between rooms | LOW | Line the inside with matte black paint/foil/black card; add opaque inserts |
| Parts do not fit | LOW | File/drill by hand; reprint only the small part with corrected tolerance |
| Thresholds wrong on site | LOW | Use "Calibrar ahora" and edit thresholds in the app live |
| ESP32 firmware hang or memory error | LOW | Reset; the watchdog plus try/except supervisor should do this automatically |
| Stale or mismatched UI | LOW | Refresh; the device resync on reconnect repairs state; restart the device if needed |
| DB bloated or slow | LOW-MEDIUM | Restore the backup DB; delete old rows; add the missing index |
| Evidence missing before delivery | HIGH | Re-run the specific tests and capture screenshots now; keep a log of what was re-run; do not fabricate results |
| Total failure on stage | MEDIUM | Switch to the recorded demo video and screenshots, show the offline-first behavior of the ESP32 alone, and explain the failure honestly |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1. Hotspot band/naming/sleep | P-NET, P-DEF | ESP32 joins the real hotspot from a cold boot 3 times in a row |
| 2. Laptop unreachable (bind, IP, isolation, port) | P-NET, P-BE | ESP32 `GET /ping` and phone browser both reach the laptop URL |
| 3. macOS firewall | P-NET, P-DEF | Request from another device succeeds with the firewall on |
| 4. Pin selection (ADC2, input-only, strapping) | P-FW | Analog values vary with Wi-Fi on; board boots with all sensors attached |
| 5. LED driving and 5 V logic | P-FW | Measured LED brightness in room light; no 5 V on any ESP32 input |
| 6. Power and transport | P-FW, P-INT, P-DEF | 1 h run on the final supply with no brownout; re-test after transport |
| 7. Calibration, scale, flicker | P-FW, P-UI, P-DEF | Hysteresis present; on-site calibration run and gestures rehearsed |
| 8. MicroPython memory/blocking/WDT/reconnect | P-FW, P-INT | 2-3 h soak with deliberate hotspot and server toggles; flat `mem_free` |
| 9. Print time and modelling | P-FAB | Per-part print estimates written; test coupon and first module printed by Day 2 |
| 10. No print fallback | P-FAB, P-INT | Fallback decision logged by Day 2; no new prints after Day 4 |
| 11. Tolerances, light bleed, cables | P-FAB, P-INT | Coupon passes; dark-room test shows no bleed |
| 12. Stale state and Auto/Manual races | P-BE, P-FW, P-UI | Kill and restart tests; two-tab test; offline lights test |
| 13. DB growth, locks, alert storm | P-BE, P-UI | Row counts after 1 h; one alert per episode; chart load under 1 s |
| 14. CDN/offline dashboard, projector | P-UI, P-DEF | Dashboard loads with internet off; tested on the phone and projector |
| 15. Evidence and documentation | P-DOC (continuous), P-DEF | Traceability table complete by Day 5; placeholder grep returns zero; Q&A rehearsal done |
| 16. No script/backup | P-DEF | Three full rehearsals; recorded backup video; frozen tagged code |

## Suggested ordering implications (for roadmap)

1. Day 0-1: P-NET spike (hotspot, firewall, bind, ping) and P-FAB kickoff (printer confirmation, coupon, modular model). These two de-risk the two largest unrecoverable failures.
2. Day 1-3: P-FW and P-BE in parallel on the breadboard using the final pin map and the desired/reported sync design.
3. Day 3-4: P-UI and first real soak run (data for reports).
4. Day 4-5: P-INT (assemble, power test, light isolation), no new prints after Day 4.
5. Day 5-6: P-DEF (on-site-style calibration, three rehearsals, recorded backup, freeze).
6. P-DOC runs from Day 1; the test and evidence table must be filled as each phase finishes.

Phases likely needing deeper phase-level research: P-NET (client isolation on the specific phone; mDNS or UDP discovery on MicroPython), P-FW (the exact sensor list: drivers, warm-up, voltage levels), P-FAB (printer bed size and the OpenSCAD toolchain on macOS). Standard patterns, unlikely to need research: P-UI, P-BE core CRUD and auth.

## Sources

- [Espressif ESP-IDF ADC docs (ADC2 conflicts with Wi-Fi; ADC1 GPIO32-39; ADC2 pin list)](https://github.com/espressif/esp-idf/blob/70109e2393/docs/en/api-reference/peripherals/adc.rst) -- HIGH
- [Espressif ESP-IDF v4.3 ADC for ESP32](https://docs.espressif.com/projects/esp-idf/en/v4.3/esp32/api-reference/peripherals/adc.html) -- HIGH
- [JLCPCB ESP32 pinout guide (safe vs avoid pins, ADC2 digital use)](https://jlcpcb.com/blog/esp32-pinout-guide) -- MEDIUM
- [Arduino forum: ESP32 and iPhone 13 hotspot connectivity](https://forum.arduino.cc/t/esp32-wifi-connectivity-issue-with-iphone13-hotspot/1127501) -- MEDIUM
- [Blynk community: ESP32 and iPhone Wi-Fi failed connection](https://community.blynk.cc/t/failed-connection-esp32-and-iphone-wifi/59658) -- MEDIUM
- [Apple Community: hotspot compatibility (Maximize Compatibility is a 12+ setting)](https://discussions.apple.com/thread/254077328) -- MEDIUM
- [MacRumors: unable to connect to Personal Hotspot](https://forums.macrumors.com/threads/unable-to-connect-to-personal-hotspot.2474193) -- LOW/MEDIUM
- [MicroPython forum: WLAN not connecting on first attempt](https://forum.micropython.org/viewtopic.php?p=57781) -- MEDIUM
- [MicroPython forum: WiFi re-connect problem](https://forum.micropython.org/viewtopic.php?p=66755) -- MEDIUM
- [Pycom forum: WLAN timeout error (busy-wait vs watchdog, ETIMEDOUT as transient)](https://forum.pycom.io/post/32542) -- LOW/MEDIUM
- [Apple Discussions: macOS Sequoia firewall preventing local LAN connections](https://discussions.apple.com/thread/255937745) -- LOW (unverified)
- [Webhook Relay: macOS AirPlay conflict with port 5000](https://webhookrelay.com/localhost/5000/) -- MEDIUM
- [TecAdmin: Flask visible on the network (host=0.0.0.0)](https://tecadmin.net/how-to-configure-flask-application-visible-on-the-network/) -- MEDIUM
- [MySensors forum: PIR false triggers and power supply decoupling](https://forum.mysensors.org/post/94936) -- MEDIUM
- [Home Assistant community: HC-SR501 and microcontroller noise](https://community.home-assistant.io/t/hc-sr501-no-good-for-esphome-change-the-docs/168483) -- MEDIUM
- [Elegoo HC-SR501 wiki (delay and sensitivity potentiometers, jumper modes)](https://wiki.elegoo.com/oshw-getting-started-kits/hcsr501) -- MEDIUM
- Domain knowledge (MicroPython memory/socket behavior, GPIO limits, strapping pins, FDM tolerances, PLA translucency): HIGH for ESP32 strapping/input-only pins and MicroPython socket handling; MEDIUM for specific tolerance values and current ratings, which should be checked against the datasheet and the user's printer.
- Not verified: iPhone/Android client isolation behavior on the user's specific phone; whether the installed MicroPython `requests` supports a timeout argument; the content of `Proyecto Integrador.pdf` (not in the repository).

---
*Pitfalls research for: ESP32 + MicroPython sensor-driven lighting maqueta with Python web dashboard, live defense over phone hotspot*
*Researched: 2026-11-09*
