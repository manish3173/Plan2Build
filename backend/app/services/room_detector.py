"""Room extraction.

Primary method: build a planar graph from wall centrelines with Shapely and
take its bounded faces. Because walls are merged *across* door and window
openings, each face is a real room, measured to wall centrelines.

Fallback (drawings whose walls do not close): seal openings by dilating the
wall mask, flood-fill free space, and take contours. Those rooms are flagged
with lower confidence because the polygon is inset by the dilation radius.
"""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union


def _to_px(x: float, y: float, ppm: float, width: int, height: int) -> tuple[float, float]:
    return x * ppm + width / 2.0, y * ppm + height / 2.0


def close_corner_gaps(
    walls_m: list[dict[str, Any]],
    max_extend_m: float = 2.0,  # Increased from 1.45 to 2.0
) -> list[dict[str, Any]]:
    """Extend free wall endpoints along their axis across corner door gaps to meet
    intersecting walls. Used only for room polygonization so 3D walls remain faithful."""
    lines = [
        LineString([(w["x1"], w["z1"]), (w["x2"], w["z2"])])
        for w in walls_m
        if math.hypot(w["x2"] - w["x1"], w["z2"] - w["z1"]) > 0.2
    ]
    if len(lines) < 3:
        return walls_m

    valid_walls = [
        w for w in walls_m
        if math.hypot(w["x2"] - w["x1"], w["z2"] - w["z1"]) > 0.2
    ]
    extended: list[dict[str, Any]] = []
    for i, w in enumerate(valid_walls):
        x1, z1, x2, z2 = w["x1"], w["z1"], w["x2"], w["z2"]
        dx, dz = x2 - x1, z2 - z1
        length = math.hypot(dx, dz)
        ux, uz = dx / length, dz / length
        p1, p2 = Point(x1, z1), Point(x2, z2)
        min_d1 = min((p1.distance(lines[j]) for j in range(len(lines)) if j != i), default=999.0)
        min_d2 = min((p2.distance(lines[j]) for j in range(len(lines)) if j != i), default=999.0)

        nx1, nz1, nx2, nz2 = x1, z1, x2, z2
        if min_d1 > 0:
            ray = LineString([(x1, z1), (x1 - ux * max_extend_m, z1 - uz * max_extend_m)])
            best_t, best_pt = max_extend_m + 1.0, None
            for j, lj in enumerate(lines):
                if j == i:
                    continue
                inter = ray.intersection(lj)
                if inter.is_empty:
                    continue
                pts = list(inter.geoms) if hasattr(inter, "geoms") else [inter]
                for pt in pts:
                    if pt.geom_type == "Point":
                        d = p1.distance(pt)
                        if 0 < d < best_t:
                            best_t, best_pt = d, pt
            if best_pt is not None:
                nx1, nz1 = float(best_pt.x), float(best_pt.y)

        if min_d2 > 0:
            ray = LineString([(x2, z2), (x2 + ux * max_extend_m, z2 + uz * max_extend_m)])
            best_t, best_pt = max_extend_m + 1.0, None
            for j, lj in enumerate(lines):
                if j == i:
                    continue
                inter = ray.intersection(lj)
                if inter.is_empty:
                    continue
                pts = list(inter.geoms) if hasattr(inter, "geoms") else [inter]
                for pt in pts:
                    if pt.geom_type == "Point":
                        d = p2.distance(pt)
                        if 0 < d < best_t:
                            best_t, best_pt = d, pt
            if best_pt is not None:
                nx2, nz2 = float(best_pt.x), float(best_pt.y)

        extended.append({**w, "x1": nx1, "z1": nz1, "x2": nx2, "z2": nz2})
    return extended


def rooms_from_centrelines(
    walls_m: list[dict[str, Any]],
    ppm: float,
    width: int,
    height: int,
    min_area_m2: float,
) -> list[dict[str, Any]]:
    if len(walls_m) < 3:
        return []
    precision_m = max(0.001, 1.5 / ppm)
    lines = [
        LineString([
            (
                round(w["x1"] / precision_m) * precision_m,
                round(w["z1"] / precision_m) * precision_m,
            ),
            (
                round(w["x2"] / precision_m) * precision_m,
                round(w["z2"] / precision_m) * precision_m,
            ),
        ])
        for w in walls_m
        if math.hypot(w["x2"] - w["x1"], w["z2"] - w["z1"]) > 0.2
    ]
    if not lines:
        return []
    try:
        noded = unary_union(lines)
        faces = list(polygonize(noded))
    except Exception:  # pragma: no cover - shapely robustness
        return []

    rooms = []
    for face in faces:
        if not isinstance(face, Polygon):
            continue
        if not face.is_valid:
            face = face.buffer(0)
        if face.is_empty or not isinstance(face, Polygon):
            continue
        area = float(face.area)
        perimeter = float(face.length)
        if area < min_area_m2:
            continue
        # Drop hairline slivers between double-drawn walls.
        if perimeter > 0 and area / perimeter < 0.12:
            continue
        coords = list(face.exterior.coords)[:-1]
        px_poly = [_to_px(x, y, ppm, width, height) for x, y in coords]
        rooms.append({
            "polygon_px": [[round(x, 2), round(y, 2)] for x, y in px_poly],
            "area_m2": round(area, 2),
            "perimeter_m": round(perimeter, 2),
            "centroid_m": [round(face.centroid.x, 2), round(face.centroid.y, 2)],
            "confidence": 0.78,
            "method": "centreline_faces",
        })

    rooms.sort(key=lambda r: (round(r["centroid_m"][1] / 1.5), r["centroid_m"][0]))
    for i, room in enumerate(rooms, start=1):
        room["name"] = f"Room {i}"
    return rooms


def _main_component(mask: np.ndarray, min_size_ratio: float = 0.01) -> np.ndarray:
    """Keep significant wall components and drop noise.
    
    Real floor plans often have multiple disconnected wall clusters (interior
    walls separated by openings, detached furniture blocks). Keep components
    that are large enough to be part of the wall network.
    
    Parameters:
        min_size_ratio: Minimum fraction of total image area to keep component
                       (reduced from 0.05 to 0.01 for better small wall retention)
    """
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return mask
    
    total_area = mask.size
    kept = np.zeros_like(mask)
    
    # Dynamic threshold based on image size
    min_pixel_area = max(50, total_area * 0.0005)  # At least 0.05% of image
    
    for i in range(1, count):
        area = stats[i, cv2.CC_STAT_AREA]
        
        # Keep components that are either large or have high aspect ratio (wall-like)
        if area > min_size_ratio * total_area or area > min_pixel_area * 2:
            kept[labels == i] = 255
        else:
            # Check if component is wall-like (elongated)
            component = np.where(labels == i, 255, 0).astype(np.uint8)
            contours, _ = cv2.findContours(component, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                contour = max(contours, key=cv2.contourArea)
                x, y, w, h = cv2.boundingRect(contour)
                aspect_ratio = max(w, h) / (min(w, h) + 1e-6)
                # Wall-like components are elongated - more lenient threshold
                if aspect_ratio > 2.5 and area > min_pixel_area:
                    kept[labels == i] = 255
    
    # If we kept nothing, fall back to largest component
    if not kept.any():
        largest = max(range(1, count), key=lambda i: stats[i, cv2.CC_STAT_AREA])
        kept = np.where(labels == largest, 255, 0).astype(np.uint8)
    
    return kept


def rooms_from_flood_fill(
    mask: np.ndarray,
    work_scale: float,
    ppm: float,
    width: int,
    height: int,
    min_area_m2: float,
    close_m: float = 1.4,
) -> list[dict[str, Any]]:
    """Segment rooms from free space when the centreline graph is broken.

    Openings are sealed with a morphological closing sized from the drawing's
    own detected door widths, so the kernel adapts to the plan instead of being
    tuned to one image. The result is measured to the inner wall faces and is
    deliberately flagged lower confidence.
    """
    if mask is None or not mask.any():
        return []
    ppm_work = ppm * work_scale
    main = _main_component(mask)

    k = max(3, int(round(close_m * ppm_work)))
    if k % 2 == 0:
        k += 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    sealed = cv2.morphologyEx(main, cv2.MORPH_CLOSE, kernel)

    free = cv2.bitwise_not(sealed)
    free = cv2.morphologyEx(free, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    # Remove the region connected to the page border (outside the building).
    h, w = free.shape
    flood = free.copy()
    ff_mask = np.zeros((h + 2, w + 2), np.uint8)
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if flood[seed[1], seed[0]]:
            cv2.floodFill(flood, ff_mask, seed, 0)

    n, labels, stats, centroids = cv2.connectedComponentsWithStats(flood, connectivity=4)
    rooms = []
    for i in range(1, n):
        area_px = stats[i, cv2.CC_STAT_AREA]
        area_m2 = area_px / (ppm_work ** 2)
        if area_m2 < min_area_m2:
            continue
        comp = np.zeros_like(flood)
        comp[labels == i] = 255
        contours, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        eps = 0.01 * cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, eps, True).reshape(-1, 2)
        if len(approx) < 3:
            continue
        px_poly = [[round(float(x) / work_scale, 2), round(float(y) / work_scale, 2)]
                   for x, y in approx]
        poly = Polygon(px_poly)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        rooms.append({
            "polygon_px": px_poly,
            "area_m2": round(float(poly.area) / (ppm ** 2), 2),
            "perimeter_m": round(float(poly.length) / ppm, 2),
            "centroid_m": [round(float(centroids[i][0]) / work_scale / ppm, 2),
                           round(float(centroids[i][1]) / work_scale / ppm, 2)],
            "confidence": 0.45,
            "method": "mask_regions",
        })

    rooms.sort(key=lambda r: (round(r["centroid_m"][1] / 1.5), r["centroid_m"][0]))
    for i, room in enumerate(rooms, start=1):
        room["name"] = f"Room {i}"
    return rooms

def _find_optimal_close_distance(
    mask: np.ndarray,
    ppm_work: float,
    min_area_m2: float,
) -> float:
    """Find the morphological closing distance that yields most plausible rooms.
    
    Searches a range of closing distances and selects the one that produces
    rooms with areas in the typical architectural range.
    """
    if mask is None or not mask.any():
        return 1.4  # Default
    
    test_distances = [0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.7, 2.0, 2.5]
    best_distance = 1.4
    best_score = -1
    
    h, w = mask.shape
    
    for close_m in test_distances:
        k = max(3, int(round(close_m * ppm_work)))
        if k % 2 == 0:
            k += 1
        
        try:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
            sealed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            free = cv2.bitwise_not(sealed)
            
            # Remove border-connected region
            flood = free.copy()
            ff_mask = np.zeros((h + 2, w + 2), np.uint8)
            cv2.floodFill(flood, ff_mask, (0, 0), 0)
            
            n, labels, stats, _ = cv2.connectedComponentsWithStats(flood, connectivity=4)
            
            # Count plausible rooms
            plausible_rooms = 0
            room_areas = []
            for i in range(1, n):
                area_px = stats[i, cv2.CC_STAT_AREA]
                area_m2 = area_px / (ppm_work ** 2)
                if area_m2 >= min_area_m2:
                    plausible_rooms += 1
                    room_areas.append(area_m2)
            
            if plausible_rooms == 0:
                continue
            
            # Score based on:
            # 1. Number of rooms (more is better, up to a point)
            # 2. Room area distribution (should have reasonable sizes)
            score = plausible_rooms
            
            # Bonus for having rooms in typical size range (10-40 m²)
            typical_rooms = sum(1 for area in room_areas if 10 <= area <= 40)
            score += typical_rooms * 0.5
            
            # Penalty for too many tiny rooms or one huge room
            if room_areas:
                max_area = max(room_areas)
                total_area = sum(room_areas)
                if total_area > 0:
                    if max_area / total_area > 0.7:  # One room dominates
                        score *= 0.7
            
            if score > best_score:
                best_score = score
                best_distance = close_m
                
        except Exception:
            continue
    
    return best_distance
