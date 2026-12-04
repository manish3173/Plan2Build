"""Assemble detected primitives into the project geometry document.

The stored document keeps geometry in *page pixels*. Metres are derived on
read using the current calibration, so changing the scale is exact and never
requires re-running detection.
"""

from __future__ import annotations

import math
from typing import Any

from . import room_detector

MIN_WALL_THICKNESS_M = 0.06
MAX_WALL_THICKNESS_M = 0.50


def build_geometry(
    detection: dict[str, Any],
    width: int,
    height: int,
    ppm: float,
    min_room_area_m2: float,
    wall_height_m: float,
    dynamic_scaling: bool = True,
) -> dict[str, Any]:
    warnings: list[str] = []

    walls: list[dict[str, Any]] = []
    for i, raw in enumerate(detection["walls"], start=1):
        x1, y1, x2, y2 = raw["x1"], raw["y1"], raw["x2"], raw["y2"]
        length_px = math.hypot(x2 - x1, y2 - y1)
        if length_px < max(10.0, min(width, height) / 100):
            continue
        thickness_px = float(raw["thickness_px"])
        thickness_m = thickness_px / ppm
        if thickness_m < MIN_WALL_THICKNESS_M or thickness_m > MAX_WALL_THICKNESS_M:
            warnings.append(
                f"Wall W{i} thickness {thickness_m:.2f} m is outside the plausible "
                "range and will be clamped for display."
            )
        openings = []
        for j, op in enumerate(raw.get("openings", []), start=1):
            offset_px = float(op["offset_m"]) * ppm
            width_px = float(op["width_m"]) * ppm
            if width_px <= 2.0:
                continue
            openings.append({
                "id": f"O{i}-{j}",
                "type": op["type"],
                "offset_px": round(offset_px, 2),
                "width_px": round(width_px, 2),
                "confidence": op.get("confidence", 0.5),
                "source": op.get("source", "auto"),
            })
        walls.append({
            "id": f"W{i}",
            "x1": round(x1, 2), "y1": round(y1, 2),
            "x2": round(x2, 2), "y2": round(y2, 2),
            "thickness_px": round(thickness_px, 2),
            "height_m": round(wall_height_m, 2),
            "confidence": raw.get("confidence", 0.5),
            "source": "auto",
            "openings": openings,
        })

    # Consistent direction so offsets are predictable in the editor and in 3D.
    for wall in walls:
        if (wall["x2"], wall["y2"]) < (wall["x1"], wall["y1"]):
            wall["x1"], wall["x2"] = wall["x2"], wall["x1"]
            wall["y1"], wall["y2"] = wall["y2"], wall["y1"]
            length_px = math.hypot(wall["x2"] - wall["x1"], wall["y2"] - wall["y1"])
            for op in wall["openings"]:
                op["offset_px"] = round(length_px - (op["offset_px"] + op["width_px"]), 2)
            wall["openings"].sort(key=lambda o: o["offset_px"])

    # Snap wall endpoints that sit close together so perpendicular walls join
    # at corners and T-junctions. Without this, small gaps at wall junctions
    # leave the centreline graph open, Shapely polygonize finds no bounded
    # faces, and room detection falls back to low-confidence flood fill.
    tol = max(6.0, min(width, height) / 90)

    points = []
    for wi, w in enumerate(walls):
        points.append((wi, "x1", "y1", w["x1"], w["y1"]))
        points.append((wi, "x2", "y2", w["x2"], w["y2"]))
    visited = [False] * len(points)
    snaps: list[tuple[list[tuple[int, str, str]], float, float]] = []
    for i in range(len(points)):
        if visited[i]:
            continue
        group = [points[i]]
        visited[i] = True
        xi, yi = points[i][3], points[i][4]
        for j in range(i + 1, len(points)):
            if visited[j]:
                continue
            xj, yj = points[j][3], points[j][4]
            if math.hypot(xj - xi, yj - yi) <= tol:
                group.append(points[j])
                visited[j] = True
        if len(group) > 1:
            cx = sum(p[3] for p in group) / len(group)
            cy = sum(p[4] for p in group) / len(group)
            snaps.append((group, cx, cy))
    for group, cx, cy in snaps:
        for wi, ax, ay, _, _ in group:
            walls[wi][ax] = round(cx, 2)
            walls[wi][ay] = round(cy, 2)

    walls_m = []
    for wall in walls:
        walls_m.append({
            "x1": (wall["x1"] - width / 2) / ppm,
            "z1": (wall["y1"] - height / 2) / ppm,
            "x2": (wall["x2"] - width / 2) / ppm,
            "z2": (wall["y2"] - height / 2) / ppm,
            "thickness": min(MAX_WALL_THICKNESS_M,
                             max(MIN_WALL_THICKNESS_M, wall["thickness_px"] / ppm)),
        })

    # Close tiny T-junction gaps left where a perpendicular wall abuts a thick wall face.
    junction_walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=0.35)  # Increased from 0.25
    rooms = room_detector.rooms_from_centrelines(
        junction_walls_m, ppm, width, height, min_room_area_m2
    )
    method = "centreline_faces"

    def _implausible(items: list[dict[str, Any]]) -> bool:
        """A single face covering most of the plan means the wall graph did not
        close: doors or missed segments left the rooms connected."""
        # Always use fallback if 0 rooms or very few rooms
        if len(items) == 0:
            return True
        if len(items) < 3:
            return True
        total = sum(r["area_m2"] for r in items)
        largest = max(r["area_m2"] for r in items)
        return total > 0 and largest / total > 0.55

    # Also bridge corner-jamb door openings when doing so splits merged spaces
    # into additional bounded rooms without losing floor coverage.
    closed_walls_m = room_detector.close_corner_gaps(walls_m, max_extend_m=2.0)  # Increased from 1.55
    closed_rooms = room_detector.rooms_from_centrelines(
        closed_walls_m, ppm, width, height, min_room_area_m2
    )
    if closed_rooms and (
        (_implausible(rooms) and (not _implausible(closed_rooms) or len(closed_rooms) > len(rooms)))
        or (len(closed_rooms) > len(rooms) and sum(r["area_m2"] for r in closed_rooms) >= 0.9 * sum(r["area_m2"] for r in rooms))
    ):
        rooms = closed_rooms

    if _implausible(rooms):
        door_widths = sorted(
            op["width_px"] / ppm
            for wall in walls
            for op in wall["openings"]
            if op["type"] == "door"
        )
        if door_widths:
            median = door_widths[len(door_widths) // 2]
            close_m = min(2.0, max(1.0, 2.0 * median))
        else:
            close_m = 1.4

        # Use optimal close distance for flood fill
        optimal_close_m = room_detector._find_optimal_close_distance(
            detection.get("mask"),
            detection.get("px_per_m_work", ppm),
            min_room_area_m2,
        )
        close_m = min(close_m, optimal_close_m)  # Use the smaller of the two
        
        # Use dynamic close distance for better room detection
        if dynamic_scaling:
            test_closes = [0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0]
            best_rooms = []
            best_score = -1.0
            
            for test_close in test_closes:
                rooms_test = room_detector.rooms_from_flood_fill(
                    detection.get("mask"), detection.get("scale", 1.0),
                    ppm, width, height, min_room_area_m2 * 0.7,
                    close_m=test_close
                )
                if not rooms_test:
                    continue
                plausible = [r for r in rooms_test if r["area_m2"] >= 2.5]
                test_area = sum(r["area_m2"] for r in rooms_test)
                max_area = max(r["area_m2"] for r in rooms_test)
                score = len(plausible) * 2.0 + len(rooms_test) * 0.5
                if test_area > 0 and max_area / test_area > 0.55:
                    score *= 0.4
                if test_area > 20:
                    score += min(test_area, 250.0) / 80.0
                
                if score > best_score:
                    best_score = score
                    best_rooms = rooms_test
            
            fallback = best_rooms
        else:
            fallback = room_detector.rooms_from_flood_fill(
                detection.get("mask"), detection.get("scale", 1.0),
                ppm, width, height, min_room_area_m2, close_m=close_m,
            )
        centreline_area = sum(r["area_m2"] for r in rooms)
        fallback_area = sum(r["area_m2"] for r in fallback)
        
        should_use_fallback = (
            fallback and (
                len(rooms) < 3 or
                (not _implausible(fallback) and _implausible(rooms)) or
                len(fallback) > len(rooms) * 1.5 or
                (not rooms and fallback_area > 20)
            )
        )
        
        if should_use_fallback:
            rooms = fallback
            method = "mask_regions"
            warnings.append(
                "Walls did not close into room loops; rooms were segmented from "
                "free space. Outlines are inset from wall faces — draw rooms "
                "manually if any are missing or merged."
            )
        elif rooms:
            warnings.append(
                f"Only {len(rooms)} enclosed room(s) were found. The walls may not "
                "form closed loops; draw the missing rooms manually."
            )

    for i, room in enumerate(rooms, start=1):
        room["id"] = f"R{i}"
        room["source"] = "auto"
        room["valid"] = len(room["polygon_px"]) >= 3 and room["area_m2"] > 0

    if not rooms:
        warnings.append("No enclosed rooms were found. Calibrate the scale or adjust the drawing.")
    if not walls:
        warnings.append("No walls were detected. Try a higher-contrast scan.")

    low_conf = [w["id"] for w in walls if w["confidence"] < 0.5]
    if low_conf:
        warnings.append(
            "Low-confidence walls: " + ", ".join(low_conf) + ". Check the 2D overlay."
        )

    return {
        "walls": walls,
        "rooms": rooms,
        "meta": {
            "warnings": warnings,
            "stats": {
                "walls": len(walls),
                "rooms": len(rooms),
                "doors": sum(1 for w in walls for o in w["openings"] if o["type"] == "door"),
                "windows": sum(1 for w in walls for o in w["openings"] if o["type"] == "window"),
                "total_floor_area_m2": round(sum(r["area_m2"] for r in rooms), 2),
                "total_wall_length_m": round(sum(
                    math.hypot(w["x2"] - w["x1"], w["y2"] - w["y1"]) / ppm for w in walls
                ), 2),
                "room_method": method,
                "candidate_lines": detection.get("stats", {}).get("candidate_lines"),
            },
        },
    }
