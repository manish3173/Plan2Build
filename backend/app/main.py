from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import ensure_dirs
from .routers import export, projects
from .services.export_service import ifc_status
from .services.ocr import ocr_status

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("plan2build")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    logger.info("IFC export available: %s", ifc_status()["available"])
    logger.info("OCR available: %s", ocr_status()["available"])
    yield


app = FastAPI(
    title="Plan2Build",
    version="1.0.0",
    description="Convert 2D architectural floor plans into interactive 3D buildings.",
    lifespan=lifespan,
)

# Local development origins are always allowed. A deployed frontend adds its
# own origin(s) through CORS_ORIGINS (comma separated) and, for Vercel preview
# deployments, an optional pattern through CORS_ORIGIN_REGEX.
_cors_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
_cors_origins += [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
_cors_origin_regex = os.environ.get("CORS_ORIGIN_REGEX") or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    logger.exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "internal server error"})


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "ifc": ifc_status(),
        "ocr": ocr_status(),
        "version": app.version,
    }


@app.get("/health", include_in_schema=False)
def health_alias() -> dict:
    """Platform health checks (Render, Fly, uptime probes) expect /health."""
    return health()


app.include_router(projects.router)
app.include_router(export.router)
