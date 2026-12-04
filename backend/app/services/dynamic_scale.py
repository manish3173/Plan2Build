"""Dynamic scale estimation for floor plans.

Estimates pixels-per-metre using:
1. Sheet text footprint (PDF text layer via ``plan_text``) matched to the
   detected building wall bounding box.
2. Architectural geometry from the clean wall mask: wall thicknesses and
   door-opening pixel widths.
"""

from __future__ import annotations

from typing import Any, Optional

import cv2
import numpy as np

from . import plan_text


def _mask_wall_bbox(mask: np.ndarray) -> tuple[float, float] | None:
    ys, xs = np.where(mask > 0)
    if xs.size == 0 or ys.size == 0:
        return None
    w_px = float(xs.max() - xs.min() + 1)
    h_px = float(ys.max() - ys.min() + 1)
    if w_px <= 10 or h_px <= 10:
        return None
    return w_px, h_px


def _walls_bbox(walls: list[dict[str, Any]]) -> tuple[float, float] | None:
    if not walls:
        return None
    xs = [c for w in walls for c in (w["x1"], w["x2"])]
    ys = [c for w in walls for c in (w["y1"], w["y2"])]
    w_px = float(max(xs) - min(xs))
    h_px = float(max(ys) - min(ys))
    if w_px <= 10 or h_px <= 10:
        return None
    return w_px, h_px


def estimate_from_pdf_footprint(
    pdf_text: str | None,
    mask: np.ndarray | None = None,
    walls: list[dict[str, Any]] | None = None,
) -> float | None:
    """Estimate px/m by matching PDF sheet footprint (e.g. ``22x35``) to the
    detected building wall bounding box."""
    if not pdf_text:
        return None
    footprint = plan_text.parse_footprint(pdf_text)
    if not footprint:
        return None

    bbox = _walls_bbox(walls) if walls else None
    if bbox is None and mask is not None:
        bbox = _mask_wall_bbox(mask)
    if bbox is None:
        return None

    w_px, h_px = bbox
    plan_ratio = w_px / max(1.0, h_px)
    fp_ratio = footprint["width_m"] / max(0.1, footprint["depth_m"])

    chosen = None
    if 0.65 <= (plan_ratio / fp_ratio) <= 1.50:
        chosen = footprint
    elif 0.65 <= (plan_ratio * fp_ratio) <= 1.50:
        chosen = {
            **footprint,
            "width_m": footprint["depth_m"],
            "depth_m": footprint["width_m"],
        }
    if chosen is None:
        return None
    return plan_text.estimate_px_per_m(w_px, h_px, chosen)


def _estimate_from_thickness_and_doors(
    mask: np.ndarray,
    dist: np.ndarray | None,
    walls: list[dict[str, Any]] | None,
    door_widths_px: list[float] | None,
) -> float | None:
    estimates: list[float] = []

    thick_samples: list[float] = []
    if walls:
        thick_samples = [float(w["thickness_px"]) for w in walls if w.get("thickness_px", 0) > 2]
    elif dist is not None:
        nz = dist[mask > 0]
        nz = nz[nz > 0]
        if nz.size > 0:
            # Sample ridge pixels along local thickness.
            thick_samples = [
                float(2.0 * np.percentile(nz, 50)),
                float(2.0 * np.percentile(nz, 85)),
            ]

    if thick_samples:
        arr = np.asarray(thick_samples, dtype=float)
        med_t = float(np.median(arr))
        p80_t = float(np.percentile(arr, 80))
        # Typical residential wall thickness: median ~0.155m, exterior p80 ~0.22m.
        est_med = med_t / 0.155
        est_ext = p80_t / 0.22
        thick_est = 0.5 * (est_med + est_ext)
        if 25.0 <= thick_est <= 400.0:
            estimates.append(thick_est)

    if door_widths_px:
        valid_doors = [d for d in door_widths_px if 25.0 <= d <= 240.0]
        if valid_doors:
            med_door = float(np.median(valid_doors))
            door_est = med_door / 0.90  # Standard door opening ~0.90 m
            if 25.0 <= door_est <= 400.0:
                estimates.append(door_est)
                if len(valid_doors) >= 2:
                    # Give door width extra weight when multiple doors agree.
                    estimates.append(door_est)

    if not estimates:
        return None

    ppm = float(np.median(estimates))
    # Sanity clamp against building span (typical residential footprint 5..35 m).
    bbox = _walls_bbox(walls) if walls else _mask_wall_bbox(mask)
    if bbox is not None:
        max_span = max(bbox)
        ppm = float(np.clip(ppm, max_span / 35.0, max_span / 4.5))

    # Snap within 6% of 100 px/m so standard 100 px/m drawings stay exact.
    if 94.0 <= ppm <= 106.0:
        return 100.0
    return round(ppm, 1)


def estimate_scale_from_mask(
    mask: np.ndarray,
    dist: np.ndarray | None = None,
    walls: list[dict[str, Any]] | None = None,
    door_widths_px: list[float] | None = None,
    pdf_text: str | None = None,
) -> tuple[float, str]:
    """Estimate px/m and scale source (``title`` or ``auto``)."""
    pdf_ppm = estimate_from_pdf_footprint(pdf_text, mask=mask, walls=walls)
    if pdf_ppm is not None:
        return float(pdf_ppm), "title"

    geom_ppm = _estimate_from_thickness_and_doors(mask, dist, walls, door_widths_px)
    if geom_ppm is not None:
        return float(geom_ppm), "auto"

    return 100.0, "auto"


def estimate_scale_simple(image: np.ndarray) -> float:
    """Initial px/m estimate directly from an image before full wall merging."""
    h, w = image.shape[:2]
    _, binary = cv2.threshold(
        cv2.GaussianBlur(image, (3, 3), 0),
        0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU,
    )
    k = max(5, min(int(round(min(h, w) / 60)), 60))
    horiz = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    vert = cv2.morphologyEx(binary, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k)))
    mask = cv2.bitwise_or(horiz, vert)
    if not mask.any():
        return 100.0
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    nz = dist[dist > 0]
    thick_nz = nz[nz >= 2.2]
    if thick_nz.size < 20:
        return 100.0
    med_t = float(2.0 * np.percentile(thick_nz, 65))
    ppm = float(np.clip(med_t / 0.16, 40.0, 250.0))
    if 92.0 <= ppm <= 108.0:
        return 100.0
    return round(ppm, 1)


def auto_detect_scale(image: np.ndarray, user_hint: Optional[float] = None) -> float:
    """Main entry point for initial scale detection with optional user hint."""
    if user_hint is not None and user_hint > 0:
        return float(user_hint)
    return estimate_scale_simple(image)
