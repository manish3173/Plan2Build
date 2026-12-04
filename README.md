# Plan2Build 

Turn a 2D floor plan (PDF, PNG, JPG) into a measurable, interactive 3D building you can inspect, correct, and export.

**Stack:** Next.js 16 + React 19 + Three.js / React Three Fiber, FastAPI + OpenCV + NumPy + Shapely + PyMuPDF, optional IfcOpenShell for IFC4.

## What it does

- Upload a drawing (PDF, PNG, JPG, WebP, TIFF — up to 40 MB)
- Detect walls, rooms, doors, and windows with OpenCV
- Calibrate scale (two-point click or direct pixels-per-metre)
- View a 2D overlay and an interactive 3D model (orbit, section, wireframe, labels)
- Correct room names, wall thickness, opening type; draw or erase walls
- Export GLB, OBJ, JSON, and IFC4 (when IfcOpenShell is installed)

## Quick start

### Backend
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

Optional: `brew install tesseract` (macOS) or `sudo apt-get install tesseract-ocr` for OCR room names and window labels.

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:3000>.

### Tests
```bash
source .venv/bin/activate
pytest backend/tests -q

cd frontend
npm run build
```




## Project structure

```
backend/          FastAPI app, OpenCV detection, storage, exports
frontend/         Next.js 16 app, 2D/3D viewers, API client
samples/          Sample floor plan + ground truth fixture
scripts/          Sample generator and debug scripts
render.yaml       Render blueprint (backend + frontend)
```

## Documentation

- [Architecture and data flow](docs/ARCHITECTURE.md)
- [Detection pipeline and limitations](docs/DETECTION_SYSTEM.md)
- [Source tree guide](docs/FILE_STRUCTURE.md)
- [Interview preparation](docs/INTERVIEW_PREP.md)
- [Deployment guide](docs/DEPLOY.md)
- [Demo recording guide](docs/DEMO.md)

## License

MIT — portfolio project. Not validated for construction, permitting, or safety use.
