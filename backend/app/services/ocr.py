"""Tesseract-backed room-label and printed-footprint recognition."""

from __future__ import annotations

import math
import re
import shutil
import statistics
from typing import Any

import cv2
import pytesseract
from shapely.geometry import Point, Polygon
from pytesseract import Output

from .plan_text import parse_footprint

_ROOM_NAMES = {
    "BEDROOM": "Bedroom",
    "LIVINGROOM": "Living Room",
    "DRAWINGROOM": "Drawing Room",
    "DRAWINGDINING": "Drawing/Dining",
    "KITCHEN": "Kitchen",
    "DINING": "Dining Room",
    "BATHROOM": "Bathroom",
    "BATH": "Bathroom",
    "TOILET": "Toilet",
    "WC": "WC",
    "PUJA": "Puja Room",
    "POOJA": "Puja Room",
    "VERANDA": "Veranda",
    "VERANDAH": "Veranda",
    "BALCONY": "Balcony",
    "HALL": "Hall",
    "STUDY": "Study",
    "STORE": "Store",
    "UTILITY": "Utility",
    "DRESSING": "Dressing Room",
}


def ocr_status() -> dict[str, Any]:
    executable = shutil.which("tesseract")
    if not executable:
        return {
            "available": False,
            "reason": "Tesseract executable not found on PATH",
        }
    return {
        "available": True,
        "version": str(pytesseract.get_tesseract_version()),
        "reason": None,
    }


def recognize_page(image: Any) -> dict[str, Any]:
    status = ocr_status()
    if not status["available"]:
        return {"available": False, "text": "", "lines": []}

    data = pytesseract.image_to_data(
        image,
        output_type=Output.DICT,
        config="--psm 11",
    )
    grouped: dict[tuple[int, int, int], dict[str, Any]] = {}
    for index, value in enumerate(data["text"]):
        text = value.strip()
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            continue
        if not text or confidence < 20:
            continue

        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        left = int(data["left"][index])
        top = int(data["top"][index])
        right = left + int(data["width"][index])
        bottom = top + int(data["height"][index])
        line = grouped.setdefault(
            key,
            {
                "tokens": [],
                "confidences": [],
                "left": left,
                "top": top,
                "right": right,
                "bottom": bottom,
            },
        )
        line["tokens"].append(text)
        line["confidences"].append(confidence)
        line["left"] = min(line["left"], left)
        line["top"] = min(line["top"], top)
        line["right"] = max(line["right"], right)
        line["bottom"] = max(line["bottom"], bottom)

    lines = []
    for line in grouped.values():
        lines.append({
            "text": " ".join(line["tokens"]),
            "confidence": sum(line["confidences"]) / len(line["confidences"]),
            "center": [
                (line["left"] + line["right"]) / 2,
                (line["top"] + line["bottom"]) / 2,
            ],
        })
    lines.sort(key=lambda line: (line["center"][1], line["center"][0]))
    return {
        "available": True,
        "text": "\n".join(line["text"] for line in lines),
        "lines": lines,
    }


def footprint_hint(text: str) -> str | None:
    footprint = parse_footprint(text)
    if not footprint or min(footprint["width_ft"], footprint["depth_ft"]) < 15:
        return None
    return text


def _is_window_label(text: str) -> bool:
    normalized = re.sub(r"[^A-Z0-9]", "", text.upper())
    return re.fullmatch(r"W{1,3}\d{0,2}", normalized) is not None


def window_markers(image: Any, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    height, width = image.shape[:2]
    x0, x1 = int(width * 0.04), int(width * 0.96)
    y0, y1 = int(height * 0.04), int(height * 0.92)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    gray_crop = gray[y0:y1, x0:x1]
    _, binary = cv2.threshold(gray_crop, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    crop_height, crop_width = gray_crop.shape

    candidates = []

    def add(text: str, confidence: float, center: list[float]) -> None:
        if confidence >= 25 and _is_window_label(text):
            candidates.append({
                "text": text,
                "confidence": confidence,
                "center": center,
            })

    for line in lines:
        add(line["text"], line["confidence"], line["center"])

    jobs = [(binary, 0)]
    for angle in (90, 270):
        rotation = (
            cv2.ROTATE_90_CLOCKWISE if angle == 90
            else cv2.ROTATE_90_COUNTERCLOCKWISE
        )
        jobs.append((cv2.rotate(binary, rotation), angle))

    if image.ndim == 3:
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        red = cv2.bitwise_or(
            cv2.inRange(hsv[y0:y1, x0:x1], (0, 45, 50), (12, 255, 255)),
            cv2.inRange(hsv[y0:y1, x0:x1], (168, 45, 50), (180, 255, 255)),
        )
        if cv2.countNonZero(red) > 20:
            for angle in (90, 270):
                rotation = (
                    cv2.ROTATE_90_CLOCKWISE if angle == 90
                    else cv2.ROTATE_90_COUNTERCLOCKWISE
                )
                jobs.append((cv2.rotate(red, rotation), angle))

    for source, angle in jobs:
        data = pytesseract.image_to_data(
            source,
            output_type=Output.DICT,
            config="--psm 11 -c tessedit_char_whitelist=Ww0123456789",
        )
        for index, text in enumerate(data["text"]):
            try:
                confidence = float(data["conf"][index])
            except (TypeError, ValueError):
                continue
            cx = int(data["left"][index]) + int(data["width"][index]) / 2
            cy = int(data["top"][index]) + int(data["height"][index]) / 2
            if angle == 0:
                center = [cx + x0, cy + y0]
            elif angle == 90:
                center = [cy + x0, crop_height - 1 - cx + y0]
            else:
                center = [crop_width - 1 - cy + x0, cx + y0]
            add(text, confidence, center)

    markers = []
    for candidate in sorted(candidates, key=lambda item: item["confidence"], reverse=True):
        if any(
            Point(candidate["center"]).distance(Point(marker["center"])) < 24
            for marker in markers
        ):
            continue
        markers.append(candidate)
    return sorted(markers, key=lambda marker: (marker["center"][1], marker["center"][0]))


def apply_window_markers(
    walls: list[dict[str, Any]],
    markers: list[dict[str, Any]],
    px_per_m: float,
    image_shape: tuple[int, ...],
) -> int:
    if px_per_m <= 0 or not walls or not markers:
        return 0

    height, width = image_shape[:2]
    max_distance_px = max(12.0, min(height, width) * 0.035)
    detected_widths = [
        float(opening["width_m"])
        for wall in walls
        for opening in wall.get("openings", [])
        if opening["type"] == "window" and 0.6 <= float(opening["width_m"]) <= 3.6
    ]
    estimated_width_m = min(
        2.0,
        max(0.8, statistics.median(detected_widths)) if detected_widths else 1.2,
    )
    changed = 0

    for marker in markers:
        if marker["confidence"] < 25:
            continue
        px, py = marker["center"]
        nearest = None
        for wall in walls:
            dx = wall["x2"] - wall["x1"]
            dy = wall["y2"] - wall["y1"]
            length_px = math.hypot(dx, dy)
            if length_px <= 0:
                continue
            t = max(0.0, min(1.0, ((px - wall["x1"]) * dx + (py - wall["y1"]) * dy) / (length_px ** 2)))
            distance = math.hypot(px - (wall["x1"] + t * dx), py - (wall["y1"] + t * dy))
            if nearest is None or distance < nearest[0]:
                nearest = (distance, wall, t, length_px)

        if nearest is None or nearest[0] > max_distance_px:
            continue
        _, wall, t, length_px = nearest
        length_m = length_px / px_per_m
        if length_m < 0.6:
            continue
        center_m = t * length_m
        existing = min(
            wall.get("openings", []),
            key=lambda opening: abs(
                float(opening["offset_m"]) + float(opening["width_m"]) / 2 - center_m
            ),
            default=None,
        )
        if existing is not None:
            opening_center = float(existing["offset_m"]) + float(existing["width_m"]) / 2
            match_distance = max(
                0.3,
                (estimated_width_m + float(existing["width_m"])) / 2,
            )
            if abs(opening_center - center_m) <= match_distance:
                if existing["type"] != "window":
                    existing["type"] = "window"
                    changed += 1
                continue

        window_width = min(estimated_width_m, length_m)
        offset_m = max(0.0, min(length_m - window_width, center_m - window_width / 2))
        wall.setdefault("openings", []).append({
            "type": "window",
            "offset_m": round(offset_m, 3),
            "width_m": round(window_width, 3),
            "fill_ratio": 0.0,
            "confidence": 0.5,
        })
        changed += 1

    return changed


def name_rooms(rooms: list[dict[str, Any]], lines: list[dict[str, Any]]) -> None:
    for room in rooms:
        if len(room.get("polygon_px", [])) < 3:
            continue
        polygon = Polygon(room["polygon_px"])
        matches = []
        for line in lines:
            if line["confidence"] < 40:
                continue
            text = line["text"]
            normalized = re.sub(r"[^A-Z]", "", text.upper())
            for label, name in _ROOM_NAMES.items():
                if label in normalized and polygon.covers(Point(line["center"])):
                    matches.append((line["confidence"], name))
        if matches:
            room["name"] = max(matches, key=lambda match: match[0])[1]
