---
quick_id: 261208-oum
slug: dia-noche-label
type: quick
wave: 1
autonomous: true
---

# Quick 261208-oum: "Día / Noche" label for the Luminosidad sensor

## Why
The LDR works as a twilight sensor (sensor crepuscular): the Sala light only reacts to movement
when there is not enough daylight. In the live panel the audience sees a raw number (e.g. 4500
"raw"); a "Día" / "Noche" badge next to it makes the reason obvious in the defense.

## Behaviour
- Applies to a sensor that is the subject of a room's `require` condition with op `<`
  (today: sensor 1 Luminosidad, threshold 7440, hyst 1472). Derive it from the rule in the DB —
  never hardcode the threshold or sensor id.
- Label, with the same hysteresis as the engine (`shared/engine.py` cond semantics — read it and
  match it exactly): **Noche** when value < threshold; **Día** when value >= threshold + hyst;
  inside the band keep the previously shown label (server-side first render with no previous state:
  compare to the threshold only).
- Shown on the dashboard Sala card next to the Luminosidad reading, updated live by the existing
  SSE stream (`static/dashboard.js`) without page reload. Spanish text, small badge, works on the
  projector and phone layouts (reuse existing CSS patterns/classes; add minimal CSS to
  `static/app.css` if needed). Unknown/no reading -> no badge (or "—"), never an error.
- Changing the threshold in the rule editor must change the label on the next update (the label
  reads the current rule).
- Optional only if trivial and consistent: the same badge on the sensors page. Do not add it to
  the report/charts.

## Task 1 — implement + tests
- Put the pure decision in one small, tested function (backend side, e.g. in `control.py` or
  `reasons.py`, whichever already builds the state snapshot sent to SSE), include the label (or the
  data the JS needs) in the state/SSE payload, render it in the template, and update it in
  `dashboard.js`. Keep the offline-assets test green (no CDN, vendored assets unchanged).
- Tests: the pure function (below threshold, above threshold+hyst, inside band keeps previous,
  None value), the dashboard HTML shows "Noche"/"Día" for a seeded reading, and the state/SSE
  payload carries it. Follow existing test patterns (tests/test_dashboard.py etc.).
- `uv run pytest -q` must pass (the known clock-dependent
  test_history::test_demo_history_fills_the_history_page_labelled_simulado failure may be ignored
  only if it is the only failure).
- Commit: `feat(261208-oum): Día / Noche label for the Luminosidad sensor`.

## Rules
- `shared/sala_config.json` has an UNCOMMITTED working-tree change (calibrated threshold 7440 /
  hyst 1472 written by tools/calibrate.py). Do NOT stage, commit, revert or edit it. Stage only the
  files you change, by explicit path.
- Never read or modify `.env` or `firmware/device_config.json`; never touch `firmware/bin/`.
  No firmware change and no deploy are needed (backend/UI only).
- uvicorn is running on port 8000 serving the live demo — do not stop it. It was started without
  --reload, so after committing, tell the orchestrator the server needs a restart to show the change
  (do not restart it yourself).
- Commits approved by the user for 2026-12-08; NO Co-Authored-By or other trailers.
- Create `261208-oum-SUMMARY.md` (frontmatter `status: complete`) in this directory; do not commit
  SUMMARY/STATE/PLAN.
