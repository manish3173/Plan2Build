# Deployment

The repository includes a Render Blueprint in `render.yaml` for the FastAPI
backend and Next.js frontend. Hosted deployment requires configuring the
frontend API URL and backend CORS origin.

## Local production smoke test

Start the backend from the repository root:

```bash
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

Confirm `http://127.0.0.1:8000/health` returns a JSON response with `status:
"ok"`. Check the `ifc` and `ocr` fields; their availability depends on the
installed platform dependencies.

In another terminal:

```bash
cd frontend
npm install
npm run build
npm run start
```

Open `http://localhost:3000`, upload a drawing, inspect the 2D/3D views, and
try JSON export. Test IFC only if the API reports it available.

## Render Blueprint

1. Push the repository to a Git provider supported by Render.
2. Create a new **Blueprint** service and select the repository. Render reads
   `render.yaml` and defines the API and frontend services.
3. Set the API service's `CORS_ORIGINS` to the exact public frontend origin,
   e.g. `https://plan2build-frontend.onrender.com`.
4. Set the frontend service's `NEXT_PUBLIC_API_URL` to the API's public HTTPS
   URL. Since this variable is referenced by the client bundle, configure it
   before the frontend build/deploy.
5. Wait for both deployments and check the API's `/health` endpoint.
6. Open the frontend and upload a drawing. Verify CORS in the browser console,
   check the scale status, and inspect detections before exporting.

The Render blueprint also configures an optional `CORS_ORIGIN_REGEX` for
Render-hosted frontend origins. Review that pattern against the actual deployed
domains before relying on it.

## Operational limitations

- `backend/data/` is filesystem storage. A hosted service with an ephemeral
  filesystem can lose uploaded projects on restart or redeploy. Use durable
  storage before treating deployment as persistent.
- Free hosting plans can sleep or impose memory and request-time limits; large
  scans and first-request latency need testing on the selected plan.
- IFC export is optional. If IfcOpenShell cannot be installed on the selected
  runtime, the API reports it unavailable and the frontend disables IFC
  export.
- Tesseract is an external system executable in addition to the Python
  wrapper. Install it in the runtime image if OCR-assisted labels and window
  markers are desired. Without it, image-based detection still runs.
- Keep uploads and project data out of public repositories. `backend/data/` is
  ignored by Git.

## Deployment checklist

- [ ] API `/health` responds with `status: "ok"`.
- [ ] Frontend points at the deployed API URL.
- [ ] API CORS allows the deployed frontend origin.
- [ ] Upload and process a small representative drawing.
- [ ] Verify scale/calibration and inspect warnings.
- [ ] Confirm GLB and JSON downloads.
- [ ] Confirm IFC download only if `ifc.available` is true.
- [ ] Confirm storage persistence matches the deployment's filesystem policy.
