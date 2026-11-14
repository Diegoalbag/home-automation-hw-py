# Phase 1: Print Started and Hotspot Proven - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-11-14
**Phase:** 01-print-started-and-hotspot-proven
**Areas discussed:** Scope (print), Sensors, Lights, Data model, Hotspot, PIR at short range, Auto rule

---

## Scope / gray-area selection

Offered: Hardware on hand, House layout & rooms, Hotspot & network setup, Breadboard engine demo.

**User's choice (free text):** "I already sorted out the print, just one room, a main living room. I just need the actual ESP32 python program and the web app."
**Notes:** OpenSCAD and coupon work dropped from Phase 1; single room.

---

## Sensors

| Option | Description | Selected |
|--------|-------------|----------|
| LDR | Analog light sensor on ADC1 | ✓ |
| PIR | Digital motion | ✓ |
| DHT11/DHT22 | Temp/humidity | |
| HC-SR04 | Ultrasonic distance | ✓ |

**User's choice:** LDR, PIR, HC-SR04. The user then shared a photo of the PIR, identified as an HC-SR501.

---

## PIR at short range

**User's question:** "This is the demo display, a hand can fit in. Does this sensor work for short distances?"
**Answer given:** Yes, it has no minimum distance, but it has a wide cone (~110°), detects motion only and has a ~2.5 s re-trigger block. Recommended: sensitivity at minimum, shroud it or mount it pointing down, and use the HC-SR04 as the primary "hand in room" gesture.

---

## Lights / Data model / Hotspot / Auto rule

| Option | Description | Selected |
|--------|-------------|----------|
| One light channel | One GPIO, one transistor | ✓ (default accepted) |
| Two or more channels | Per-zone rules | |
| Generic tables, one room seeded | Rooms/sensors/rules as data | ✓ (default accepted) |
| Hardcode single room | Simpler schema | |
| iPhone / Android / unsure | Hotspot phone | Unsure → known-network list + configurable host (default accepted) |

**Auto rule proposed and accepted:** light ON when dark (LDR) AND (HC-SR04 hand < threshold OR PIR motion), held N seconds after the last detection; thresholds and hold editable from the app.
**User's choice:** "Let's work with that."

## Claude's Discretion

- Repo layout, exact GPIO numbers, the JSON shape of the require/trigger/hold rule, numeric defaults, and the firmware HTTP client choice.

## Deferred Ideas

- Update ROADMAP.md and REQUIREMENTS.md for the single-room, already-printed maqueta.
