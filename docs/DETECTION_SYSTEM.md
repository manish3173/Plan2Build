# Floor-plan detection

This document describes the detection path used by the current API. It is a
best-effort computer-vision pipeline; it does not guarantee a complete or
construction-ready model for arbitrary drawings.

## Request path

`backend/app/services/pipeline.py` orchestrates processing for a selected
project page:

1. Read the rendered page, preserving its source-image dimensions.
2. If calibration is not user-provided, collect PDF text where available and
   run Tesseract OCR when its executable is installed.
3. Use a parsed building-footprint hint where available; otherwise
   `wall_detector.py` estimates scale from wall thickness and detected door
   widths. The estimator falls back to 100 px/m when it has no usable signal.
4. Preprocess the image into wall and opening masks. Detect line segments with
   probabilistic Hough transforms, merge collinear segments, estimate thickness,
   and examine gaps for likely doors or windows.
5. Apply OCR room labels and associate nearby `W`/`W1` labels with walls.
   A window label can reclassify an existing opening or add an opening whose
   width is estimated; the API adds a warning to verify its position and size.
6. Pass the detections to `geometry_builder.py`. Room polygons are first
   reconstructed from wall-centreline faces using Shapely. If those faces look
   incomplete or implausible, the builder can use free-space mask regions and
   report that fallback in metadata.
7. Store source geometry in page pixels. `pipeline.geometry_payload()` derives
   metre values from the current calibration for the API response.

The detector also emits warnings for conditions such as missing walls,
low-confidence walls, incomplete room loops, or unavailable OCR. OCR is
optional at runtime: without the Tesseract executable, image-based detection
continues but text-assisted names, footprint hints, and window-label hints are
skipped.

## OCR and scale boundaries

The API's active OCR implementation is `backend/app/services/ocr.py`. It
recognizes supported room labels, printed footprint text, and window markers.
OCR confidence thresholds and geometric proximity checks filter candidates,
but do not guarantee correctness.

The active scale path is `backend/app/services/dynamic_scale.py`. Scale
estimates based on typical wall thickness or door width are assumptions about
architectural conventions. Users should verify the scale or calibrate from
known dimensions before relying on measurements.

The separate `text_detector.py` and `robust_scale_estimator.py` modules are
not called by the current `pipeline.process_page()` request path. They should
not be described as active API features.

## Validation

Run the backend tests with:

```bash
./.venv/bin/python -m pytest backend/tests -q
```

The tests cover the generated sample's expected wall/opening counts and room
areas, auto-scale behavior, a synthetic plan at another scale, OCR parsing and
window-label behavior, API operations, and geometry helpers. The current
backend suite has 40 passing tests. This is regression coverage for fixtures,
not a multi-plan accuracy benchmark.

For frontend validation:

```bash
cd frontend
npm run build
```

The frontend package does not currently define an `npm test` script.

## Known limitations

- Broken, faint, low-resolution, heavily hatched, or furniture-dense drawings
  can produce missing or merged walls and rooms.
- Door/window classification from gap width and ink density is heuristic.
- OCR-derived window widths are estimated and must be checked against the
  source plan.
- Automatic scale is not guaranteed; calibrate when measurements matter.
- Confidence values are ranking/inspection signals, not statistically
  calibrated probabilities.
- The current room fallback can produce outlines inset from wall faces or
  incorrect segmentation.
- The generated sample and synthetic tests do not establish accuracy on
  arbitrary real-world drawings.
- The resulting geometry is not validated for construction, permitting, or
  safety use.

For architecture, storage, and coordinate details, see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). For an interview-oriented system
walkthrough, see [docs/INTERVIEW_PREP.md](docs/INTERVIEW_PREP.md).
