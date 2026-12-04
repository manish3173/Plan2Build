"""Orchestration: detection, calibration and the 3D-ready geometry payload."""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..config import (
    DEFAULT_PX_PER_M,
    DOOR_HEIGHT_M,
    WINDOW_HEIGHT_M,
    WINDOW_SILL_M,
)
from . import geometry_builder, ocr, plan_text
from .area_calculator import polygon_area, polygon_centroid, polygon_perimeter
from .storage import store
from .wall_detector import detect_walls

MAX_THICKNESS = geometry_builder.MAX_WALL_THICKNESS_M
MIN_THICKNESS = geometry_builder.MIN_WALL_THICKNESS_M


def _extract_pdf_text(project: dict[str, Any], page: int) -> str | None:
    if (project.get("source") or {}).get("kind") != "pdf":
        return None
    pdf_path = store.project_dir(project["id"]) / "original.pdf"
    if not pdf_path.exists():
        return None
    try:
        import pymupdf

        with pymupdf.open(pdf_path) as doc:
            if 0 <= page < doc.page_count:
                return doc[page].get_text()
    except Exception:
        return None
    return None


def _scale_hint_text(pdf_text: str | None, ocr_text: str) -> str | None:
    if plan_text.parse_footprint(pdf_text or ""):
        return pdf_text
    return ocr.footprint_hint(ocr_text)


def process_page(project: dict[str, Any], page: int, opts) -> dict[str, Any]:
    page_file = store.page_path(project["id"], page)
    if not page_file.exists():
        raise FileNotFoundError(f"page {page} not rendered")

    color = cv2.imread(str(page_file), cv2.IMREAD_COLOR)
    if color is None:
        raise ValueError("page image could not be read")
    gray = cv2.cvtColor(color, cv2.COLOR_BGR2GRAY)

    calib = project.get("calibration") or {}
    if opts.px_per_m:
        ppm = float(opts.px_per_m)
        if calib.get("calibrated") and abs(float(calib.get("px_per_m") or 0) - ppm) < 1e-6:
            source, calibrated = calib.get("source", "manual"), True
        else:
            source, calibrated = "manual", True
    elif calib.get("calibrated") and calib.get("px_per_m"):
        ppm = float(calib["px_per_m"])
        source = calib.get("source", "manual")
        calibrated = True
    else:
        ppm, source, calibrated = DEFAULT_PX_PER_M, "assumed", False

    # Re-estimate scale whenever the drawing is not user-calibrated.
    use_auto_scale = not calibrated
    ocr_result = ocr.recognize_page(gray)
    window_markers = (
        ocr.window_markers(color, ocr_result["lines"])
        if ocr_result["available"] else []
    )
    pdf_text = _extract_pdf_text(project, page) if use_auto_scale else None
    if use_auto_scale:
        pdf_text = _scale_hint_text(pdf_text, ocr_result["text"])

    detection = detect_walls(
        gray, ppm if not use_auto_scale else -1,
        detect_diagonals=opts.detect_diagonals,
        bridge_openings=opts.bridge_openings,
        auto_scale=use_auto_scale,
        pdf_text=pdf_text,
    )
    ocr_windows = ocr.apply_window_markers(
        detection["walls"],
        window_markers,
        detection["px_per_m_work"] / detection.get("scale", 1.0),
        gray.shape,
    )
    if use_auto_scale and detection.get("scale_source"):
        ppm = detection["px_per_m_work"] / detection.get("scale", 1.0)
        source = detection["scale_source"]
        calibrated = False

    built = geometry_builder.build_geometry(
        detection, gray.shape[1], gray.shape[0], ppm,
        opts.min_room_area_m2, opts.wall_height_m,
        dynamic_scaling=use_auto_scale,
    )
    ocr.name_rooms(built["rooms"], ocr_result["lines"])

    project["source"]["page"] = page
    project["source"]["width"] = int(gray.shape[1])
    project["source"]["height"] = int(gray.shape[0])
    project["calibration"] = {"px_per_m": round(ppm, 2), "source": source, "calibrated": calibrated}
    project["settings"]["wall_height_m"] = opts.wall_height_m
    project["settings"]["min_room_area_m2"] = opts.min_room_area_m2
    project["walls"] = built["walls"]
    project["rooms"] = built["rooms"]
    project["meta"] = built["meta"]
    project["meta"]["processed"] = True
    project["meta"]["processed_at"] = project["updated_at"]
    project["meta"]["scale_warning"] = None
    return store.save(project)


def _opening_spec(kind: str, wall_height: float, ppm: float,
                  offset_px: float, width_px: float) -> dict[str, Any]:
    if kind == "door":
        sill, height = 0.0, min(DOOR_HEIGHT_M, max(1.6, wall_height - 0.3))
    elif kind == "window":
        sill = min(WINDOW_SILL_M, max(0.0, wall_height - 0.6))
        height = min(WINDOW_HEIGHT_M, max(0.4, wall_height - sill))
    else:
        sill, height = 0.0, wall_height
    return {
        "offset_m": round(offset_px / ppm, 3),
        "width_m": round(width_px / ppm, 3),
        "sill_m": round(sill, 3),
        "height_m": round(height, 3),
    }


def geometry_payload(project: dict[str, Any]) -> dict[str, Any]:
    source = project.get("source") or {}
    width = int(source.get("width") or 0)
    height = int(source.get("height") or 0)
    calib = project.get("calibration") or {}
    ppm = float(calib.get("px_per_m") or DEFAULT_PX_PER_M)
    wall_height_default = float(project.get("settings", {}).get("wall_height_m", 3.0))

    def to_m(px: float, py: float) -> list[float]:
        return [round((px - width / 2.0) / ppm, 4),
                round((py - height / 2.0) / ppm, 4)]

    walls = []
    xs: list[float] = []
    zs: list[float] = []
    for wall in project.get("walls", []):
        start = to_m(wall["x1"], wall["y1"])
        end = to_m(wall["x2"], wall["y2"])
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        thickness = min(MAX_THICKNESS, max(MIN_THICKNESS, wall["thickness_px"] / ppm))
        wall_height = float(wall.get("height_m") or wall_height_default)
        openings = []
        for op in wall.get("openings", []):
            spec = _opening_spec(op["type"], wall_height, ppm,
                                 float(op["offset_px"]), float(op["width_px"]))
            if spec["offset_m"] >= length:
                continue
            spec["width_m"] = min(spec["width_m"], length - spec["offset_m"])
            if spec["width_m"] <= 0.05:
                continue
            openings.append({
                "id": op["id"],
                "type": op["type"],
                **spec,
                "confidence": op.get("confidence", 0.5),
                "source": op.get("source", "auto"),
            })
        openings.sort(key=lambda o: o["offset_m"])
        walls.append({
            "id": wall["id"],
            "start": start,
            "end": end,
            "length_m": round(length, 3),
            "thickness_m": round(thickness, 3),
            "height_m": round(wall_height, 3),
            "confidence": wall.get("confidence", 0.5),
            "source": wall.get("source", "auto"),
            "openings": openings,
        })
        xs.extend([start[0], end[0]])
        zs.extend([start[1], end[1]])

    rooms = []
    room_polys = []
    for room in project.get("rooms", []):
        polygon = [to_m(px, py) for px, py in room["polygon_px"]]
        area = polygon_area(polygon)
        perimeter = polygon_perimeter(polygon)
        cx, cz = polygon_centroid(polygon)
        valid = len(polygon) >= 3 and area > 0
        room_id = room.get("id") or f"R{len(rooms) + 1}"
        rooms.append({
            "id": room_id,
            "name": room.get("name", room_id),
            "polygon": polygon,
            "area_m2": round(area, 2),
            "perimeter_m": round(perimeter, 2),
            "centroid": [round(cx, 3), round(cz, 3)],
            "height_m": round(wall_height_default, 3),
            "confidence": room.get("confidence", 0.5),
            "source": room.get("source", "auto"),
            "method": room.get("method"),
            "valid": valid,
        })
        xs.extend(p[0] for p in polygon)
        zs.extend(p[1] for p in polygon)
        if valid:
            room_polys.append(Polygon(polygon))

    # Floor slab: union of room outlines, extended to wall faces.
    slabs: list[list[list[float]]] = []
    if room_polys:
        try:
            union = unary_union([p.buffer(0.18) for p in room_polys]).buffer(-0.06)
            geoms = list(union.geoms) if union.geom_type == "MultiPolygon" else [union]
            for geom in geoms:
                if geom.geom_type != "Polygon" or geom.area < 0.5:
                    continue
                coords = list(geom.simplify(0.02).exterior.coords)[:-1]
                slabs.append([[round(x, 3), round(y, 3)] for x, y in coords])
        except Exception:  # pragma: no cover - degenerate input
            slabs = []

    if xs and zs:
        bounds = {
            "min": [round(min(xs), 3), round(min(zs), 3)],
            "max": [round(max(xs), 3), round(max(zs), 3)],
            "width_m": round(max(xs) - min(xs), 3),
            "depth_m": round(max(zs) - min(zs), 3),
        }
    else:
        bounds = {"min": [0, 0], "max": [0, 0], "width_m": 0, "depth_m": 0}

    stats = dict(project.get("meta", {}).get("stats") or {})
    stats.update({
        "walls": len(walls),
        "rooms": len(rooms),
        "doors": sum(1 for w in walls for o in w["openings"] if o["type"] == "door"),
        "windows": sum(1 for w in walls for o in w["openings"] if o["type"] == "window"),
        "total_floor_area_m2": round(sum(r["area_m2"] for r in rooms), 2),
        "total_wall_length_m": round(sum(w["length_m"] for w in walls), 2),
    })

    warnings = list(project.get("meta", {}).get("warnings") or [])
    if project.get("meta", {}).get("scale_warning"):
        warnings.insert(0, project["meta"]["scale_warning"])

    return {
        "project_id": project["id"],
        "name": project["name"],
        "units": "m",
        "page": {
            "index": source.get("page", 0),
            "width": width,
            "height": height,
            "image_url": f"/api/projects/{project['id']}/page/{source.get('page', 0)}.png",
        },
        "calibration": {
            "px_per_m": ppm,
            "source": calib.get("source", "assumed"),
            "calibrated": bool(calib.get("calibrated")),
        },
        "bounds": bounds,
        "wall_height_m": wall_height_default,
        "walls": walls,
        "rooms": rooms,
        "slabs": slabs,
        "stats": stats,
        "warnings": warnings,
    }



def detect_floor_plan_dynamic(image, user_ppm=None):
    """Dynamic floor plan detection wrapper."""
    from .wall_detector import detect_walls
    from .geometry_builder import build_geometry
    from .dynamic_scale import auto_detect_scale
    
    h, w = image.shape[:2]
    
    # Use auto-scale if no user ppm provided
    if user_ppm is None or user_ppm <= 0:
        estimated_ppm = auto_detect_scale(image)
        detection = detect_walls(image, -1, auto_scale=True)
        ppm = detection["px_per_m_work"] / detection.get("scale", 1.0)
    else:
        detection = detect_walls(image, user_ppm, auto_scale=False)
        ppm = user_ppm
    
    # Build geometry with dynamic scaling enabled
    geometry = build_geometry(
        detection,
        w,
        h,
        ppm,
        min_room_area_m2=1.0,  # Lower threshold for small rooms
        wall_height_m=3.0,
        dynamic_scaling=True,  # Enable dynamic features
    )
    
    # Add scale info
    if user_ppm is None or user_ppm <= 0:
        geometry["meta"]["scale_info"] = {
            "estimated_ppm": ppm,
            "source": "auto",
        }
    
    return geometry
