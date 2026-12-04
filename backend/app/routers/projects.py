from __future__ import annotations

import math
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from shapely.geometry import Polygon

from ..config import (
    ALLOWED_IMAGE_EXT,
    ALLOWED_PDF_EXT,
    DEFAULT_PX_PER_M,
    MAX_PDF_PAGES,
    MAX_UPLOAD_BYTES,
)
from ..models.schemas import (
    CalibrationRequest,
    EraseRequest,
    OpeningUpdate,
    ProcessOptions,
    ProjectUpdate,
    RoomCreate,
    RoomUpdate,
    WallCreate,
    WallUpdate,
)
from ..services import image_processor, pdf_processor
from ..services import room_detector, geometry_builder
from ..services.overlay import render_overlay
from ..services.pipeline import geometry_payload, process_page
from ..services.storage import store

MIN_WALL_THICKNESS_M = geometry_builder.MIN_WALL_THICKNESS_M
MAX_WALL_THICKNESS_M = geometry_builder.MAX_WALL_THICKNESS_M

router = APIRouter(prefix="/api/projects", tags=["projects"])


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _load(project_id: str) -> dict:
    try:
        return store.get(project_id)
    except (KeyError, ValueError):
        raise HTTPException(status_code=404, detail="project not found")


def _bundle(project: dict) -> dict:
    return {"project": project, "geometry": geometry_payload(project)}


def _invalidate_overlay(project_id: str) -> None:
    store.overlay_path(project_id).unlink(missing_ok=True)


def _set_source(project: dict, kind: str, filename: str, pages: int,
                width: int, height: int) -> dict:
    project["source"] = {
        "kind": kind,
        "filename": filename,
        "pages": pages,
        "page": 0,
        "width": width,
        "height": height,
    }
    return store.save(project)


# --------------------------------------------------------------------------- #
# Projects
# --------------------------------------------------------------------------- #
@router.get("")
def list_projects() -> list[dict]:
    return store.list()


@router.post("", status_code=201)
async def create_project(
    file: UploadFile = File(...),
    name: str | None = Form(None),
) -> dict:
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXT | ALLOWED_PDF_EXT:
        raise HTTPException(
            status_code=415,
            detail=f"unsupported file type '{ext or 'none'}'. Use PDF, PNG or JPG.",
        )
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="uploaded file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
        )

    project = store.create(name or Path(filename).stem or "Untitled project")
    project_dir = store.project_dir(project["id"])
    (project_dir / f"original{ext}").write_bytes(data)

    try:
        if ext in ALLOWED_PDF_EXT:
            pages = pdf_processor.render_pages(project_dir / f"original{ext}", project_dir)
            if not pages:
                raise ValueError("PDF produced no pages")
            first = pages[0]
            project = _set_source(project, "pdf", filename, len(pages),
                                  first["width"], first["height"])
            project["source"]["rendered_pages"] = len(pages)
            project["meta"]["warnings"] = (
                [f"Only the first {MAX_PDF_PAGES} pages were rendered."]
                if len(pages) == MAX_PDF_PAGES else []
            )
            project = store.save(project)
        else:
            image = image_processor.decode_image(data)
            width, height = image_processor.save_page(
                image, store.page_path(project["id"], 0)
            )
            project = _set_source(project, "image", filename, 1, width, height)
    except ValueError as exc:
        store.delete(project["id"])
        raise HTTPException(status_code=400, detail=str(exc))

    return _bundle(project)




@router.get("/{project_id}")
def get_project(project_id: str) -> dict:
    return _bundle(_load(project_id))


@router.patch("/{project_id}")
def update_project(project_id: str, body: ProjectUpdate) -> dict:
    project = _load(project_id)
    if body.name is not None:
        project["name"] = body.name.strip()
    if body.wall_height_m is not None:
        project["settings"]["wall_height_m"] = body.wall_height_m
        for wall in project.get("walls", []):
            wall["height_m"] = body.wall_height_m
    if body.wall_thickness_m is not None:
        project["settings"]["wall_thickness_m"] = body.wall_thickness_m
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str) -> Response:
    _load(project_id)
    store.delete(project_id)
    return Response(status_code=204)


@router.get("/{project_id}/page/{page}.png")
def get_page(project_id: str, page: int) -> FileResponse:
    project = _load(project_id)
    path = store.page_path(project_id, page)
    if not path.exists():
        raise HTTPException(status_code=404, detail="page not found")
    return FileResponse(path, media_type="image/png",
                        headers={"Cache-Control": "no-store"})


@router.get("/{project_id}/overlay.png")
def get_overlay(project_id: str, refresh: bool = False) -> FileResponse:
    project = _load(project_id)
    if not project.get("source"):
        raise HTTPException(status_code=409, detail="project has no uploaded drawing")
    out = store.overlay_path(project_id)
    if refresh or not out.exists():
        page = int(project["source"].get("page", 0))
        image = render_overlay(project, store.page_path(project_id, page))
        import cv2

        cv2.imwrite(str(out), image)
    return FileResponse(out, media_type="image/png",
                        headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- #
# Processing
# --------------------------------------------------------------------------- #
@router.post("/{project_id}/process")
def process(project_id: str, options: ProcessOptions | None = None) -> dict:
    project = _load(project_id)
    if not project.get("source"):
        raise HTTPException(status_code=409, detail="upload a drawing first")
    options = options or ProcessOptions()
    pages = int(project["source"].get("pages") or 1)
    if options.page >= pages:
        raise HTTPException(status_code=400,
                            detail=f"page {options.page} out of range (0..{pages - 1})")
    try:
        project = process_page(project, options.page, options)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    _invalidate_overlay(project_id)
    return _bundle(project)


@router.post("/{project_id}/calibration")
def calibrate(project_id: str, body: CalibrationRequest) -> dict:
    project = _load(project_id)
    if body.px_per_m:
        ppm = float(body.px_per_m)
        source = "manual"
    elif body.p1 and body.p2 and body.length_m:
        dist = math.hypot(body.p2[0] - body.p1[0], body.p2[1] - body.p1[1])
        if dist < 5:
            raise HTTPException(status_code=400,
                                detail="reference points are too close together")
        ppm = dist / body.length_m
        source = "reference"
    else:
        raise HTTPException(
            status_code=400,
            detail="provide px_per_m, or p1, p2 and length_m",
        )
    project["calibration"] = {
        "px_per_m": round(ppm, 4),
        "source": source,
        "calibrated": True,
    }
    project["meta"]["scale_warning"] = None
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


# --------------------------------------------------------------------------- #
# Manual correction
# --------------------------------------------------------------------------- #
@router.post("/{project_id}/rooms", status_code=201)
def create_room(project_id: str, body: RoomCreate) -> dict:
    project = _load(project_id)
    ppm = float(project["calibration"].get("px_per_m") or 100.0)
    poly = Polygon([(float(x), float(y)) for x, y in body.polygon_px])
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.geom_type != "Polygon" or poly.area <= 0:
        raise HTTPException(status_code=400, detail="polygon is not a valid room outline")

    rooms = project.setdefault("rooms", [])
    used = {r["id"] for r in rooms}
    index = len(rooms) + 1
    while f"R{index}" in used:
        index += 1
    centroid = poly.centroid
    room = {
        "id": f"R{index}",
        "name": (body.name or f"Room {index}").strip(),
        "polygon_px": [[round(float(x), 2), round(float(y), 2)] for x, y in body.polygon_px],
        "area_m2": round(float(poly.area) / (ppm ** 2), 2),
        "perimeter_m": round(float(poly.length) / ppm, 2),
        "centroid_m": [round(float(centroid.x) / ppm, 2),
                       round(float(centroid.y) / ppm, 2)],
        "confidence": 1.0,
        "method": "manual",
        "source": "manual",
        "valid": True,
    }
    rooms.append(room)
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.post("/{project_id}/walls", status_code=201)
def create_wall(project_id: str, body: WallCreate) -> dict:
    """Create a wall manually, in page pixels, then re-detect rooms."""
    project = _load(project_id)
    ppm = float(project["calibration"].get("px_per_m") or DEFAULT_PX_PER_M)
    thickness_m = body.thickness_m or float(
        project["settings"].get("wall_thickness_m", 0.15)
    )
    height_m = body.height_m or float(project["settings"].get("wall_height_m", 3.0))
    thickness_px = thickness_m * ppm

    walls = project.setdefault("walls", [])
    used = {w["id"] for w in walls}
    index = len(walls) + 1
    while f"W{index}" in used:
        index += 1
    wall = {
        "id": f"W{index}",
        "x1": round(float(body.x1), 2),
        "y1": round(float(body.y1), 2),
        "x2": round(float(body.x2), 2),
        "y2": round(float(body.y2), 2),
        "thickness_px": round(thickness_px, 2),
        "height_m": round(height_m, 2),
        "confidence": 1.0,
        "source": "manual",
        "openings": [],
    }
    walls.append(wall)

    # Re-run room detection on the updated wall graph.
    width = int(project["source"].get("width") or 0)
    height = int(project["source"].get("height") or 0)
    walls_m = [
        {
            "x1": (float(w.get("x1", 0)) - width / 2) / ppm,
            "z1": (float(w.get("y1", 0)) - height / 2) / ppm,
            "x2": (float(w.get("x2", 0)) - width / 2) / ppm,
            "z2": (float(w.get("y2", 0)) - height / 2) / ppm,
            "thickness": min(
                MAX_WALL_THICKNESS_M,
                max(MIN_WALL_THICKNESS_M, float(w.get("thickness_px", 0)) / ppm),
            ),
        }
        for w in walls
        if w.get("id") not in set()
    ]

    # Close small gaps at wall junctions so rooms form closed loops
    walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=0.35)
    rooms = room_detector.rooms_from_centrelines(
        walls_m, ppm, width, height,
        float(project["settings"].get("min_room_area_m2", 1.5)),
    )
    if not rooms:
        walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=2.0)
        rooms = room_detector.rooms_from_centrelines(
            walls_m, ppm, width, height,
            float(project["settings"].get("min_room_area_m2", 1.5)),
        )
    for i, room in enumerate(rooms, start=1):
        room["id"] = room.get("id") or f"R{i}"
        room.setdefault("name", f"Room {i}")
        room.setdefault("source", "auto")
    project["rooms"] = rooms
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.delete("/{project_id}/rooms/{room_id}")
def delete_room(project_id: str, room_id: str) -> dict:
    project = _load(project_id)
    before = len(project.get("rooms", []))
    project["rooms"] = [r for r in project.get("rooms", []) if r["id"] != room_id]
    if len(project["rooms"]) == before:
        raise HTTPException(status_code=404, detail="room not found")
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.patch("/{project_id}/rooms/{room_id}")
def update_room(project_id: str, room_id: str, body: RoomUpdate) -> dict:
    project = _load(project_id)
    room = next((r for r in project.get("rooms", []) if r["id"] == room_id), None)
    if room is None:
        raise HTTPException(status_code=404, detail="room not found")
    if body.name is not None:
        room["name"] = body.name.strip()
    if body.polygon is not None:
        if len(body.polygon) < 3:
            raise HTTPException(status_code=400,
                                detail="a room polygon needs at least 3 points")
        room["polygon_px"] = body.polygon
        room["valid"] = True
        room["source"] = "manual"
    if body.source is not None:
        room["source"] = body.source
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.patch("/{project_id}/openings/{opening_id}")
def update_opening(project_id: str, opening_id: str, body: OpeningUpdate) -> dict:
    project = _load(project_id)
    ppm = float(project["calibration"].get("px_per_m") or 100.0)
    found = None
    for wall in project.get("walls", []):
        for op in wall.get("openings", []):
            if op["id"] == opening_id:
                found = (wall, op)
                break
        if found:
            break
    if not found:
        raise HTTPException(status_code=404, detail="opening not found")
    wall, op = found
    length_px = math.hypot(wall["x2"] - wall["x1"], wall["y2"] - wall["y1"])
    if body.type is not None:
        op["type"] = body.type
        op["source"] = "manual"
    if body.width_m is not None:
        op["width_px"] = body.width_m * ppm
        op["source"] = "manual"
    if body.offset_m is not None:
        op["offset_px"] = body.offset_m * ppm
        op["source"] = "manual"
    if body.source is not None:
        op["source"] = body.source
    op["offset_px"] = max(0.0, min(op["offset_px"], length_px - 1))
    op["width_px"] = max(2.0, min(op["width_px"], length_px - op["offset_px"]))
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.patch("/{project_id}/walls/{wall_id}")
def update_wall(project_id: str, wall_id: str, body: WallUpdate) -> dict:
    project = _load(project_id)
    wall = next((w for w in project.get("walls", []) if w["id"] == wall_id), None)
    if wall is None:
        raise HTTPException(status_code=404, detail="wall not found")
    ppm = float(project["calibration"].get("px_per_m") or 100.0)
    if body.thickness_m is not None:
        wall["thickness_px"] = body.thickness_m * ppm
        wall["source"] = "manual"
    if body.height_m is not None:
        wall["height_m"] = body.height_m
        wall["source"] = "manual"
    if body.source is not None:
        wall["source"] = body.source
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


@router.post("/{project_id}/erase")
def erase_walls(project_id: str, body: EraseRequest) -> dict:
    """Remove selected walls by ID, then re-detect rooms."""
    project = _load(project_id)
    if not project.get("source"):
        raise HTTPException(status_code=409, detail="upload a drawing first")
    page = body.page if body.page is not None else int(project["source"].get("page", 0))

    walls = project.setdefault("walls", [])
    before = len(walls)
    target_ids = set(body.wall_ids)
    project["walls"] = [w for w in walls if w.get("id") not in target_ids]
    if len(project["walls"]) == before:
        raise HTTPException(status_code=404, detail="no matching walls found")

    # Re-run room detection on the remaining wall graph so merged rooms appear.
    calib = project.get("calibration") or {}
    ppm = float(calib.get("px_per_m") or DEFAULT_PX_PER_M)
    width = int(project["source"].get("width") or 0)
    height = int(project["source"].get("height") or 0)

    walls_m = [
        {
            "x1": (float(w.get("x1", 0)) - width / 2) / ppm,
            "z1": (float(w.get("y1", 0)) - height / 2) / ppm,
            "x2": (float(w.get("x2", 0)) - width / 2) / ppm,
            "z2": (float(w.get("y2", 0)) - height / 2) / ppm,
            "thickness": min(
                MAX_WALL_THICKNESS_M,
                max(MIN_WALL_THICKNESS_M, float(w.get("thickness_px", 0)) / ppm),
            ),
        }
        for w in project["walls"]
        if w.get("id") not in target_ids
    ]

    # Close small gaps at wall junctions so rooms form closed loops
    walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=0.35)
    rooms = room_detector.rooms_from_centrelines(
        walls_m, ppm, width, height,
        float(project["settings"].get("min_room_area_m2", 1.5)),
    )
    if not rooms:
        walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=2.0)
        rooms = room_detector.rooms_from_centrelines(
            walls_m, ppm, width, height,
            float(project["settings"].get("min_room_area_m2", 1.5)),
        )
    for i, room in enumerate(rooms, start=1):
        room["id"] = f"R{i}"
        room.setdefault("name", f"Room {i}")
        room.setdefault("source", "auto")
    project["rooms"] = rooms
    _invalidate_overlay(project_id)
    return _bundle(store.save(project))


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
@router.get("/{project_id}/export.json")
def export_json(project_id: str) -> JSONResponse:
    project = _load(project_id)
    payload = geometry_payload(project)
    return JSONResponse(
        payload,
        headers={
            "Content-Disposition":
                f'attachment; filename="{project["id"]}-geometry.json"'
        },
    )
