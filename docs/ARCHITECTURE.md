# Architecture

Plan2Build is a two-part local-first application:

- **FastAPI backend:** accepts drawings, stores project documents, detects
  geometry, converts measurements, and provides JSON/IFC exports.
- **Next.js frontend:** manages the project workflow, displays the source plan
  and detection overlay, renders an interactive Three.js model, and exports
  GLB/OBJ from the browser.

## Request and data flow

```text
PDF / raster upload
       │
       ▼
FastAPI project router ──► source file + rendered page images + project.json
       │
       ▼
pipeline.process_page()
  ├─ read page image and optional PDF text
  ├─ OCR hints (when Tesseract is installed)
  ├─ wall_detector: masks → lines → walls and openings
  ├─ geometry_builder / room_detector: room polygons
  └─ persist source-pixel geometry and calibration
       │
       ├── geometry_payload() → metre-based API response
       │
       ├── browser 2D overlay and Three.js scene
       └── JSON / optional IFC export
```

Each project is persisted under `backend/data/projects/<project-id>/`.
The project JSON is the source of truth; uploaded originals, rendered PDF
pages, and cached overlays are separate files. The store is filesystem-based
and intended for local, single-user use.

## Coordinate and measurement model

Walls and room polygons are stored in the source page's pixel coordinates.
The calibration stores `px_per_m`; the API converts page coordinates to metres
around the page centre when building a geometry response:

```text
x_m = (x_px - page_width / 2) / px_per_m
z_m = (y_px - page_height / 2) / px_per_m
```

The image's y-axis maps to the model's depth axis. Recalibration changes the
derived measurements without re-running computer vision. Measurements are only
as trustworthy as the selected calibration; automatic scale estimates should
be verified where dimensions matter.

## Detection stages

1. **Input preparation:** PDF pages are rasterized and raster images are
   validated. PDF pages are rendered with a target maximum edge set in
   `backend/app/config.py`.
2. **OCR and scale hints:** `ocr.py` uses Tesseract if available to recognize
   supported room labels, printed footprint hints, and `W`/`W1` window labels.
   PDF text can also supply footprint hints. `dynamic_scale.py` estimates
   pixels-per-metre from footprint, wall-thickness, and door-width heuristics;
   it falls back to 100 px/m when no signal is usable.
3. **Wall detection:** `wall_detector.py` binarizes the page, builds masks for
   solid and double-line/hatch walls, extracts line segments with
   `HoughLinesP`, merges collinear candidates, and estimates wall thickness.
4. **Openings:** gaps along merged wall spans are sampled and classified
   heuristically using width and ink density. OCR window markers near walls may
   reclassify an opening or add an opening with estimated width and position.
   The pipeline reports that these OCR-based positions and widths need review.
5. **Rooms:** Shapely nodes wall centrelines and polygonizes bounded faces.
   `geometry_builder.py` may try a free-space mask-region fallback when faces
   are absent or appear implausible. Fallback room outlines may be inset,
   missing, or merged and should be checked against the drawing.
6. **Response:** room areas, perimeters, wall dimensions, bounds, and slabs are
   derived for the frontend from the stored pixel geometry and current scale.

Confidence values are heuristic review signals, not statistically calibrated
probabilities. See [DETECTION_SYSTEM.md](DETECTION_SYSTEM.md) for caveats and
validation scope.

## Frontend responsibilities

`Dashboard.jsx` owns project data and shared UI state. The API client is in
`frontend/src/services/api.js`. `FloorPlanViewer.jsx` draws the plan and
overlay in a 2D canvas and supports wall drawing and erasure. `Building3DViewer`
constructs the model with React Three Fiber and Three.js, provides selection
and camera controls, and exposes browser-side GLB/OBJ export.

The frontend provides room rename/delete, wall drawing/erasure, opening type
edits, wall-thickness edits, and calibration. The backend has an endpoint for
creating room polygons, but there is currently no frontend room-outline
drawing tool.

## 3D geometry and exports

Walls are positioned along their centreline. `wallSolids()` divides them into
box meshes around detected openings, with sills under windows and lintels above
openings. This avoids Boolean/CSG operations in the browser model.

| Format | Implementation | Scope |
| --- | --- | --- |
| GLB | Browser, Three.js `GLTFExporter` | Building meshes in the scene group |
| OBJ | Browser, Three.js `OBJExporter` | Building mesh geometry |
| JSON | FastAPI | Project geometry in metres, with calibration and metadata |
| IFC4 | FastAPI, optional IfcOpenShell | Walls as split solids and floor slabs |

IFC openings are represented as gaps in wall solids; the current exporter does
not create fully attributed `IfcDoor` or `IfcWindow` entities. The API reports
IFC capability and the UI disables IFC export when IfcOpenShell is unavailable.

## Design trade-offs

- **Pixels persisted, metres derived:** scale corrections are cheap and do not
  accumulate conversion rounding, but every consumer must use the same
  transform.
- **Classical CV plus geometric processing:** stages are inspectable and run
  locally, but drawing quality and conventions affect detection.
- **Centreline room faces:** produces consistent geometry from wall networks,
  but is not necessarily the same as clear internal floor area.
- **Box segments instead of CSG:** simple deterministic meshes and exports,
  though less semantically rich than a BIM authoring model.
- **Filesystem persistence:** easy to inspect and run locally, but not a
  multi-user database or durable hosted storage.

## Validation

Backend tests are in `backend/tests/` and cover API behavior, geometry helpers,
OCR hints, and generated/synthetic detection fixtures. The generated plan is a
regression fixture, not a representative real-world accuracy benchmark.

```bash
./.venv/bin/python -m pytest backend/tests -q
cd frontend
npm run build
```
