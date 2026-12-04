# Demo recording guide

Use this as a short outline, not a memorized narration. Demonstrate the
application with a drawing you have already tested and describe uncertainty
honestly.

## Before recording

- Start the backend and frontend and verify the backend `/health` response.
- Upload the selected drawing once and check that processing completes.
- Verify the scale status and note any warnings, including OCR-inferred window
  positions or widths.
- Test an export format that is actually enabled in this environment.
- Close unrelated windows and notifications; record at a readable resolution.

## Suggested two-minute walkthrough

### 0:00–0:15 — Problem and input

Show the upload panel and briefly explain that a floor-plan image becomes
editable geometry and a 3D visualization.

### 0:15–0:40 — Detection

Upload a prepared plan. Show the detected walls, rooms, and openings in the 2D
overlay. Point out the calibration state and any warnings. Do not imply that
test-fixture counts generalize to every plan.

### 0:40–1:05 — Model

Switch to the 3D view, orbit the model, select a room or wall, and show its
measurements. Optionally demonstrate a camera preset or section cut.

### 1:05–1:25 — Correction

Change a supported property such as wall thickness or opening type, or draw
and erase a wall in the 2D view. Explain that users should inspect detections
because scale and classifications can be uncertain.

### 1:25–1:45 — Export

Open the Export panel and download GLB or JSON. Try IFC only when the backend
reports IFC support. Explain that IFC is geometry-focused and does not contain
fully attributed door/window entities.

### 1:45–2:00 — Evidence and limits

Show the backend test command and say what the generated fixture tests cover.
Mention that those tests are regression checks, not a broad real-world
accuracy benchmark. Finish with one concrete next step, such as evaluating a
diverse, consented set of plans.

## Test command

```bash
./.venv/bin/python -m pytest backend/tests -q
```

For frontend validation, run `cd frontend && npm run build`. The frontend
package does not currently define an `npm test` script.
