---
quick_id: 261208-oum
slug: dia-noche-label
status: complete
commits: 1
plan_head_before: d9842ab
completed: 2026-12-08
---

# Quick 261208-oum: Día / Noche label for the Luminosidad sensor

A small "Día" / "Noche" badge now sits next to the Luminosidad reading on the dashboard Sala card and on the sensors page, updated live by the SSE stream.

## What changed
- `backend/app/reasons.py`: `day_night(value, rule, prev=None)` reuses the engine's `cond`, so it has the same hysteresis. Noche when value < threshold, Día when value >= threshold + hyst, previous label kept inside the band, None without a reading. `in_day_night_band` flags the band.
- `backend/app/web.py` (`build_view`): the subject of a room's `require` rule with op `<` is derived from the rules in the DB (no hardcoded id or threshold). Each sensor gets `day_night` = `{text, hold}`, or None when it has no such rule. `text` is the threshold-only label. `hold` means the value is inside the band. It travels in the SSE snapshot/delta and `/api/state`.
- Templates: new `_daynight.html` partial, included in `_room.html` and `sensors.html`. It is hidden when there is no reading.
- `static/dashboard.js`: `applyDayNight` updates the badge from each event and keeps the shown label while `hold` is true.
- `static/app.css`: minimal `.daynight` pill (larger on the projector, no new assets).
- `tests/test_day_night.py` (new): pure function cases, view payload, `/api/state`, dashboard and sensors HTML, a threshold change through the rule editor, and the JS hook.

## Verification
`uv run pytest -q` -> `429 passed in 152.07s (0:02:32)`.

## Deviations
None. The badge was also added to the sensors page, which the plan allowed as optional. Nothing was added to the report or charts.

## Notes
- The server has no memory of the previous label. Inside the band the server-rendered or SSE text is threshold-only, and the browser keeps the label it already shows. A fresh page load that lands inside the band therefore shows the threshold-only label.
- `shared/sala_config.json` was not touched or staged. `.env`, `firmware/device_config.json` and `firmware/bin/` were not touched.
- uvicorn on port 8000 was not stopped. It was started without `--reload`, so it must be restarted to show the badge.
