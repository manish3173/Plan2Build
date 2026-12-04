# Project structure

This is a compact map of first-party application code. It intentionally omits
virtual environments, installed packages, generated frontend output, and local
project uploads.

```text
backend/
  app/
    main.py                    FastAPI app, health endpoints, router setup
    config.py                  Defaults and data paths
    models/schemas.py          Request validation
    routers/
      projects.py              Upload, process, calibrate, edit, erase, export JSON
      export.py                Export status and IFC download
    services/
      storage.py               Project JSON and uploaded/rendered file storage
      pdf_processor.py         PDF page rendering
      image_processor.py       Raster-image validation and page setup
      pipeline.py              Processing orchestration and metre payload
      wall_detector.py         Wall masks, line merging, thickness, openings
      room_detector.py         Centreline faces and free-space fallback
      geometry_builder.py      Detection cleanup, room reconstruction, metadata
      ocr.py                   Active Tesseract labels, footprint, window hints
      dynamic_scale.py         Active scale estimation
      plan_text.py             Printed-footprint parsing
      export_service.py        JSON/IFC geometry export
      overlay.py               Diagnostic server-rendered overlay
      area_calculator.py       Polygon measurement helpers
  tests/
    test_api.py
    test_area_calculator.py
    test_detection.py
    test_ocr.py
frontend/
  src/app/                     Next.js routes, layout, global styles
  src/components/
    Dashboard.jsx              Application state and workflow
    FloorPlanViewer.jsx        2D plan and interactive overlay
    Building3DViewer.jsx       Three.js scene and GLB/OBJ export
    RoomInspector.jsx          Room/wall/opening inspection and edits
    GeometryControls.jsx       Model display and geometry controls
    ExportPanel.jsx            Export options
  src/services/api.js          Backend API client
  src/utils/geometry.js        Wall solids and shared geometry helpers
  src/**/*.test.*              Vitest component, API, and utility tests
samples/
  sample_apartment.png         Generated regression fixture
  sample_ground_truth.json     Fixture dimensions and expected geometry
scripts/
  make_sample.py               Regenerate the fixture
  debug_detect.py              Local detection diagnostic
docs/
  ARCHITECTURE.md
  DEMO.md
  DEPLOY.md
  INTERVIEW_PREP.md
DETECTION_SYSTEM.md            Current detection behavior and limitations
README.md                      Setup, features, API, and limitations
```

## Active versus standalone detection modules

The API request path is `pipeline.process_page()`. It uses
`wall_detector.py`, `geometry_builder.py`, `room_detector.py`, and `ocr.py`;
the wall detector invokes `dynamic_scale.py` when scale is uncalibrated.

`text_detector.py` and `robust_scale_estimator.py` are separate
standalone/alternative modules; they are not called by the current API
pipeline. Do not describe their functionality as active product behavior
without integrating and testing it first.

## Tests

Backend tests run with `./.venv/bin/python -m pytest backend/tests -q`.
The frontend package currently provides a production build check with
`cd frontend && npm run build`; it does not define a test script.
