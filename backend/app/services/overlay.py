"""Render detection results over the source drawing."""

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from .pipeline import geometry_payload


def _pt(p: list[float]) -> tuple[int, int]:
    return int(round(p[0])), int(round(p[1]))


def render_overlay(project: dict[str, Any], page_image_path) -> np.ndarray:
    image = cv2.imread(str(page_image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError("page image missing")
    h, w = image.shape[:2]
    base = image.copy()

    overlay = image.copy()
    for room in project.get("rooms", []):
        poly = np.array([[int(round(x)), int(round(y))] for x, y in room["polygon_px"]],
                        dtype=np.int32)
        if len(poly) < 3:
            continue
        cv2.fillPoly(overlay, [poly], (90, 200, 120))
    image = cv2.addWeighted(overlay, 0.16, image, 0.84, 0)

    for room in project.get("rooms", []):
        poly = np.array([[int(round(x)), int(round(y))] for x, y in room["polygon_px"]],
                        dtype=np.int32)
        if len(poly) < 3:
            continue
        cv2.polylines(image, [poly], True, (80, 210, 120), 2, cv2.LINE_AA)

    # Walls: centreline drawn at detected thickness.
    for wall in project.get("walls", []):
        p1 = (int(round(wall["x1"])), int(round(wall["y1"])))
        p2 = (int(round(wall["x2"])), int(round(wall["y2"])))
        thickness = max(2, int(round(wall.get("thickness_px", 6))))
        cv2.line(image, p1, p2, (240, 170, 60), thickness, cv2.LINE_AA)

    # Openings: orange doors, cyan windows.
    for wall in project.get("walls", []):
        x1, y1 = wall["x1"], wall["y1"]
        x2, y2 = wall["x2"], wall["y2"]
        length = math.hypot(x2 - x1, y2 - y1) or 1.0
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        for op in wall.get("openings", []):
            a = op["offset_px"]
            b = a + op["width_px"]
            pa = (int(round(x1 + ux * a)), int(round(y1 + uy * a)))
            pb = (int(round(x1 + ux * b)), int(round(y1 + uy * b)))
            color = (60, 160, 255) if op["type"] == "door" else (255, 220, 90)
            cv2.line(image, pa, pb, color, 5, cv2.LINE_AA)

    # Room labels with live area.
    payload = geometry_payload(project)
    ppm = payload["calibration"]["px_per_m"]
    font_scale = max(0.4, min(0.9, w / 2200))
    for room, room_m in zip(project.get("rooms", []), payload["rooms"]):
        poly = np.array([[int(round(x)), int(round(y))] for x, y in room["polygon_px"]],
                        dtype=np.int32)
        if len(poly) < 3:
            continue
        m = cv2.moments(poly)
        if m["m00"] == 0:
            continue
        cx, cy = int(m["m10"] / m["m00"]), int(m["m01"] / m["m00"])
        label = f"{room_m['name']}  {room_m['area_m2']:.1f} m2"
        cv2.putText(image, label, (cx - 60, cy), cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale, (25, 30, 40), 4, cv2.LINE_AA)
        cv2.putText(image, label, (cx - 60, cy), cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale, (245, 245, 245), 1, cv2.LINE_AA)

    # Legend.
    pad = 12
    box_w, box_h = 250, 76
    cv2.rectangle(image, (pad, h - pad - box_h), (pad + box_w, h - pad),
                  (25, 25, 28), -1)
    cv2.rectangle(image, (pad, h - pad - box_h), (pad + box_w, h - pad),
                  (70, 70, 78), 1)
    items = [("walls", (240, 170, 60)), ("doors", (60, 160, 255)),
             ("windows", (255, 220, 90))]
    for i, (name, color) in enumerate(items):
        y = h - pad - box_h + 18 + i * 20
        cv2.line(image, (pad + 12, y), (pad + 34, y), color, 4)
        cv2.putText(image, name, (pad + 44, y + 5), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (220, 220, 225), 1, cv2.LINE_AA)

    return image
