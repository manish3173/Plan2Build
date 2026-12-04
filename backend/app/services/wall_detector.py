"""Detect walls and openings in a raster floor plan.

The pipeline supports solid dark/colored walls as well as double-lined and
hatched architectural CAD walls. Thin dimension lines, page borders, title
blocks, and periodic stair treads are excluded so only structural walls remain.

Coordinates in this module are pixels of the *source page image*. Detection
runs on a downscaled copy when the page is very large; results are mapped back.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

import cv2
import numpy as np

MAX_WORK_EDGE = 2400

# Cap used for initial pixel-scale thresholds before a drawing's scale is known.
DETECT_PPM_CAP = 100.0


def _get_dynamic_params(h: int, w: int) -> dict[str, float]:
    """Get dynamic parameters based on image size."""
    min_dim = min(h, w)
    return {
        "min_len_factor": min_dim / 60,
        "max_gap_factor": min_dim / 400,
        "bridge_cap": min_dim * 0.30,
        "hough_threshold_factor": min_dim / 50,
    }


# --------------------------------------------------------------------------- #
# Preprocessing
# --------------------------------------------------------------------------- #
def to_gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _binarize_pair(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(wall_source, openings_binary)`` with ink = 255.

    On clean bright-background digital drawings, Otsu preserves solid colored or
    shaded wall fills without hollowing out their interiors, while adaptive
    thresholding preserves faint thin window glazing lines for opening classification.
    On unevenly lit scans, CLAHE + adaptive thresholding suppresses shadow blobs.
    """
    p50, p90 = np.percentile(gray, [50, 90])
    clean_bg = (p50 >= 205) and ((p90 - p50) <= 40)

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    blur_enh = cv2.GaussianBlur(enhanced, (3, 3), 0)
    adaptive = cv2.adaptiveThreshold(
        blur_enh, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 41, 9
    )

    if clean_bg:
        blur_raw = cv2.GaussianBlur(gray, (3, 3), 0)
        _, otsu = cv2.threshold(blur_raw, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        ink_fraction = float(np.count_nonzero(otsu)) / otsu.size
        if 0.002 < ink_fraction < 0.45:
            openings_bin = cv2.medianBlur(cv2.bitwise_or(otsu, adaptive), 3)
            return otsu, openings_bin

    _, otsu_enh = cv2.threshold(blur_enh, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink_fraction = float(np.count_nonzero(otsu_enh)) / otsu_enh.size
    if 0.002 < ink_fraction < 0.45:
        binary = cv2.bitwise_and(adaptive, otsu_enh)
        if np.count_nonzero(binary) < 0.25 * np.count_nonzero(adaptive):
            binary = adaptive
    else:
        binary = adaptive
    binary = cv2.medianBlur(binary, 3)
    return binary, binary


def binarize(gray: np.ndarray) -> np.ndarray:
    """Ink = 255."""
    wall_src, _ = _binarize_pair(gray)
    return wall_src


def _remove_small_components(binary: np.ndarray, min_area: int) -> np.ndarray:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    out = np.zeros_like(binary)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= min_area:
            out[labels == i] = 255
    return out


def _drop_page_banners(mask: np.ndarray) -> np.ndarray:
    """Drop full-width or full-height solid header/footer bars touching page edges."""
    h, w = mask.shape
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return mask
    out = mask.copy()
    for i in range(1, n):
        x, y, bw, bh, _ = stats[i]
        touches_tb = (y <= 2 or y + bh >= h - 2) and bw > 0.75 * w
        touches_lr = (x <= 2 or x + bw >= w - 2) and bh > 0.75 * h
        if touches_tb or touches_lr:
            out[labels == i] = 0
    return out


def _line_kernels(length: int, diagonals: bool) -> list[np.ndarray]:
    length = max(5, length)
    kernels = [
        cv2.getStructuringElement(cv2.MORPH_RECT, (length, 1)),
        cv2.getStructuringElement(cv2.MORPH_RECT, (1, length)),
    ]
    if diagonals:
        diag = np.eye(length, dtype=np.uint8)
        kernels.append(diag)
        kernels.append(np.fliplr(diag))
    return kernels


def _suppress_stair_ladders(thin_segs: list[dict[str, Any]]) -> set[int]:
    """Identify periodic parallel thin-line ladders (stair treads / grids)."""
    stair_indices: set[int] = set()
    for i, si in enumerate(thin_segs):
        ux, uy, nx, ny, li, angi = (
            si["ux"], si["uy"], si["nx"], si["ny"], si["L"], si["ang"]
        )
        ti0, ti1 = sorted([
            si["s"]["x1"] * ux + si["s"]["y1"] * uy,
            si["s"]["x2"] * ux + si["s"]["y2"] * uy,
        ])
        rho_i = si["s"]["x1"] * nx + si["s"]["y1"] * ny
        neighbors = [(rho_i, i)]
        for j, sj in enumerate(thin_segs):
            if i == j:
                continue
            if _angle_diff(angi, sj["ang"]) > math.radians(3.0):
                continue
            if not (0.35 * li <= sj["L"] <= 2.8 * li):
                continue
            tj0, tj1 = sorted([
                sj["s"]["x1"] * ux + sj["s"]["y1"] * uy,
                sj["s"]["x2"] * ux + sj["s"]["y2"] * uy,
            ])
            ov = min(ti1, tj1) - max(ti0, tj0)
            if ov >= max(20.0, 0.35 * min(li, sj["L"])):
                rho_j = 0.5 * (
                    (sj["s"]["x1"] + sj["s"]["x2"]) * nx
                    + (sj["s"]["y1"] + sj["s"]["y2"]) * ny
                )
                if abs(rho_j - rho_i) <= 220.0:
                    neighbors.append((rho_j, j))
        if len(neighbors) < 4:
            continue
        neighbors.sort()
        dedup = [neighbors[0]]
        for r, j in neighbors[1:]:
            if r - dedup[-1][0] > 6.0:
                dedup.append((r, j))
        if len(dedup) < 4:
            continue
        run = [dedup[0]]
        for r, j in dedup[1:]:
            if 8.0 <= r - run[-1][0] <= 65.0:
                run.append((r, j))
            else:
                if len(run) >= 4:
                    gaps = [run[m + 1][0] - run[m][0] for m in range(len(run) - 1)]
                    if min(gaps) > 0 and max(gaps) <= 1.8 * min(gaps):
                        for _, idx_s in run:
                            stair_indices.add(idx_s)
                run = [(r, j)]
        if len(run) >= 4:
            gaps = [run[m + 1][0] - run[m][0] for m in range(len(run) - 1)]
            if min(gaps) > 0 and max(gaps) <= 1.8 * min(gaps):
                for _, idx_s in run:
                    stair_indices.add(idx_s)
    return stair_indices


def _fill_double_line_walls(
    wall_src: np.ndarray,
    dist_solid: np.ndarray,
    k: int,
    diagonals: bool,
    allow_unhatched_fallback: bool = False,
) -> np.ndarray:
    """Detect parallel double-line walls with hatching (e.g. CAD plans) and fill
    their hatched bands into a solid wall mask. Window and door voids remain open."""
    h, w = wall_src.shape
    h_closed = cv2.morphologyEx(wall_src, cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8))
    v_closed = cv2.morphologyEx(wall_src, cv2.MORPH_CLOSE, np.ones((3, 1), np.uint8))
    thin_raw = cv2.bitwise_or(
        cv2.morphologyEx(h_closed, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1))),
        cv2.morphologyEx(v_closed, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k))),
    )
    if diagonals:
        d_closed = cv2.morphologyEx(wall_src, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        diag = np.eye(k, dtype=np.uint8)
        thin_raw = cv2.bitwise_or(thin_raw, cv2.morphologyEx(d_closed, cv2.MORPH_OPEN, diag))
        thin_raw = cv2.bitwise_or(thin_raw, cv2.morphologyEx(d_closed, cv2.MORPH_OPEN, np.fliplr(diag)))
    thin_raw = _drop_page_banners(thin_raw)

    min_line = max(20, int(round(min(h, w) / 55)))
    lines = cv2.HoughLinesP(
        thin_raw, 1, np.pi / 360, threshold=20, minLineLength=min_line, maxLineGap=6
    )
    if lines is None:
        return np.zeros_like(wall_src)

    raw_thin = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        length = math.hypot(x2 - x1, y2 - y1)
        if length >= min_line:
            raw_thin.append({
                "x1": float(x1), "y1": float(y1),
                "x2": float(x2), "y2": float(y2),
                "len": length,
            })
    segs = merge_segments(raw_thin, thickness=4.0, bridge_px=8.0, min_len_px=min_line)

    thin_segs: list[dict[str, Any]] = []
    for s in segs:
        n_s = max(5, int(s["len"] / 5))
        vals = []
        for idx in range(n_s + 1):
            t = idx / n_s
            px = int(round(s["x1"] + (s["x2"] - s["x1"]) * t))
            py = int(round(s["y1"] + (s["y2"] - s["y1"]) * t))
            if 0 <= py < h and 0 <= px < w:
                vals.append(float(dist_solid[py, px]))
        if vals and float(np.median(vals)) < 2.6:
            dx, dy = s["x2"] - s["x1"], s["y2"] - s["y1"]
            length = math.hypot(dx, dy)
            if length > 0:
                ux, uy = dx / length, dy / length
                thin_segs.append({
                    "s": s, "ux": ux, "uy": uy, "nx": -uy, "ny": ux,
                    "L": length, "ang": math.atan2(dy, dx) % math.pi,
                })

    stair_indices = _suppress_stair_ladders(thin_segs)
    min_sep = 6.0
    max_sep = min(50.0, min(h, w) * 0.032)
    double_mask = np.zeros_like(wall_src)

    def _pair_pass(require_hatching: bool) -> None:
        for i in range(len(thin_segs)):
            if i in stair_indices:
                continue
            si = thin_segs[i]
            ux, uy, nx, ny, li, angi = si["ux"], si["uy"], si["nx"], si["ny"], si["L"], si["ang"]
            rho_i = si["s"]["x1"] * nx + si["s"]["y1"] * ny
            ti0, ti1 = sorted([
                si["s"]["x1"] * ux + si["s"]["y1"] * uy,
                si["s"]["x2"] * ux + si["s"]["y2"] * uy,
            ])
            for j in range(i + 1, len(thin_segs)):
                if j in stair_indices:
                    continue
                sj = thin_segs[j]
                if _angle_diff(angi, sj["ang"]) > math.radians(3.0):
                    continue
                tj0, tj1 = sorted([
                    sj["s"]["x1"] * ux + sj["s"]["y1"] * uy,
                    sj["s"]["x2"] * ux + sj["s"]["y2"] * uy,
                ])
                ov0, ov1 = max(ti0, tj0), min(ti1, tj1)
                ov = ov1 - ov0
                if ov < max(20.0, 0.25 * min(li, sj["L"])):
                    continue
                rho_j = 0.5 * (
                    (sj["s"]["x1"] + sj["s"]["x2"]) * nx
                    + (sj["s"]["y1"] + sj["s"]["y2"]) * ny
                )
                d = rho_j - rho_i
                ad = abs(d)
                if not (min_sep <= ad <= max_sep):
                    continue
                rho_mid = rho_i + 0.5 * d

                if not require_hatching:
                    if ov >= max(40.0, 4.0 * ad) and ad <= min(32.0, min(h, w) * 0.022):
                        p1 = (int(round(ux * ov0 + nx * rho_mid)), int(round(uy * ov0 + ny * rho_mid)))
                        p2 = (int(round(ux * ov1 + nx * rho_mid)), int(round(uy * ov1 + ny * rho_mid)))
                        cv2.line(double_mask, p1, p2, 255, int(round(ad + 3)))
                    continue

                inner_half = max(1.0, 0.5 * ad - 3.0)
                steps = max(8, int(ov / 2))
                step_fills = []
                for st in range(steps):
                    t = ov0 + ov * (st + 0.5) / steps
                    hits, cnt = 0, 0
                    for frac in (-0.6, -0.2, 0.2, 0.6):
                        r = rho_mid + frac * inner_half
                        px = int(round(ux * t + nx * r))
                        py = int(round(uy * t + ny * r))
                        if 0 <= py < h and 0 <= px < w:
                            cnt += 1
                            if wall_src[py, px]:
                                hits += 1
                    step_fills.append(hits / cnt if cnt else 0.0)
                arr = np.asarray(step_fills, dtype=float)
                win = min(len(arr), 11)
                smoothed = np.convolve(arr, np.ones(win) / win, mode="same")
                hatched = smoothed >= 0.08
                if hatched.sum() * 2 < min(25, ov * 0.25):
                    continue

                in_run, run_start = False, 0
                for idx_h, flag in enumerate(hatched):
                    if flag and not in_run:
                        in_run, run_start = True, idx_h
                    elif not flag and in_run:
                        in_run = False
                        a_t = ov0 + ov * run_start / steps
                        b_t = ov0 + ov * idx_h / steps
                        if b_t - a_t >= 15:
                            p1 = (int(round(ux * a_t + nx * rho_mid)), int(round(uy * a_t + ny * rho_mid)))
                            p2 = (int(round(ux * b_t + nx * rho_mid)), int(round(uy * b_t + ny * rho_mid)))
                            cv2.line(double_mask, p1, p2, 255, int(round(ad + 3)))
                if in_run:
                    a_t = ov0 + ov * run_start / steps
                    if ov1 - a_t >= 15:
                        p1 = (int(round(ux * a_t + nx * rho_mid)), int(round(uy * a_t + ny * rho_mid)))
                        p2 = (int(round(ux * ov1 + nx * rho_mid)), int(round(uy * ov1 + ny * rho_mid)))
                        cv2.line(double_mask, p1, p2, 255, int(round(ad + 3)))

    _pair_pass(require_hatching=True)
    if allow_unhatched_fallback and not double_mask.any():
        _pair_pass(require_hatching=False)
    return double_mask


def _prune_isolated_islands(mask: np.ndarray) -> np.ndarray:
    """Keep the main building wall network and drop distant logos/title blocks."""
    if not mask.any():
        return mask
    h, w = mask.shape
    bridge_k = max(35, min(75, int(round(min(h, w) * 0.045))))
    if bridge_k % 2 == 0:
        bridge_k += 1
    grouped = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bridge_k, bridge_k)),
    )
    gn, glabels, gstats, _ = cv2.connectedComponentsWithStats(grouped, connectivity=8)
    if gn <= 2:
        return mask

    # Measure actual wall pixel counts (not dilated group area) per cluster.
    actual_areas = [int(np.count_nonzero(mask[glabels == i])) for i in range(1, gn)]
    if not actual_areas or max(actual_areas) == 0:
        return mask
    main_idx = 1 + max(range(len(actual_areas)), key=lambda idx: actual_areas[idx])
    max_actual = actual_areas[main_idx - 1]
    mx, my, mw, mh, _ = gstats[main_idx]

    keep_mask = np.zeros_like(mask)
    for i in range(1, gn):
        actual_a = actual_areas[i - 1]
        gx, gy, gw, gh, _ = gstats[i]
        inside_main = (
            gx + gw > mx and gx < mx + mw
            and gy + gh > my and gy < my + mh
        )
        if i == main_idx or (inside_main and actual_a >= 0.015 * max_actual) or actual_a >= 0.15 * max_actual:
            keep_mask[glabels == i] = 255
    return cv2.bitwise_and(mask, keep_mask)


def build_wall_mask(binary: np.ndarray, px_per_m: float, diagonals: bool = True) -> np.ndarray:
    """Keep only architectural wall bands (solid thick walls or hatched double-line
    walls). Text, dimension lines, page borders, title boxes, stair treads, and
    thin window glazing lines drop out so openings appear as gaps."""
    h, w = binary.shape
    k_ppm = int(round(0.25 * px_per_m)) if px_per_m > 0 else 0
    k_img = int(round(min(h, w) / 60))
    k = max(5, min(max(k_ppm, k_img), 90))

    # 1. Solid walls from straight orthogonal strokes (no 3x3 close before open so
    #    45-deg counter hatching drops out).
    solid_raw = np.zeros_like(binary)
    for kernel in _line_kernels(k, diagonals=False):
        solid_raw = cv2.bitwise_or(solid_raw, cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel))
    if diagonals:
        for kernel in _line_kernels(k, diagonals=True)[2:]:
            solid_raw = cv2.bitwise_or(solid_raw, cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel))
    solid_raw = _drop_page_banners(solid_raw)

    dist_solid = cv2.distanceTransform(solid_raw, cv2.DIST_L2, 5)
    max_wall_r = max(18.0, min(h, w) * 0.025)
    thick_core = ((dist_solid >= 2.2) & (dist_solid <= max_wall_r)).astype(np.uint8) * 255
    thick_walls = cv2.bitwise_and(cv2.dilate(thick_core, np.ones((5, 5), np.uint8)), solid_raw)
    thick_walls = cv2.morphologyEx(thick_walls, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    # 2. Double-line / hatched walls (for CAD drawings whose walls are hollow outlines).
    sparse_thick = float(np.count_nonzero(thick_walls)) / binary.size < 0.012
    double_walls = _fill_double_line_walls(
        binary, dist_solid, k, diagonals=False, allow_unhatched_fallback=sparse_thick
    )

    combined = cv2.bitwise_or(thick_walls, double_walls)
    combined = _prune_isolated_islands(combined)
    min_area = max(12, (k // 2) ** 2)
    return _remove_small_components(combined, min_area)


# --------------------------------------------------------------------------- #
# Segment merging
# --------------------------------------------------------------------------- #
def _seg_angle(seg: dict[str, float]) -> float:
    a = math.atan2(seg["y2"] - seg["y1"], seg["x2"] - seg["x1"])
    return a % math.pi


def _angle_diff(a: float, b: float) -> float:
    d = abs(a - b) % math.pi
    return min(d, math.pi - d)


def _merge_group(group: list[dict[str, float]], thickness: float,
                 bridge_px: float, min_len_px: float) -> list[dict[str, float]]:
    if not group:
        return []
    sx = sum(math.cos(2 * _seg_angle(s)) * s["len"] for s in group)
    sy = sum(math.sin(2 * _seg_angle(s)) * s["len"] for s in group)
    theta = 0.5 * math.atan2(sy, sx)
    dx, dy = math.cos(theta), math.sin(theta)
    nx, ny = -dy, dx

    items = []
    for s in group:
        p1 = np.array([s["x1"], s["y1"]], dtype=float)
        p2 = np.array([s["x2"], s["y2"]], dtype=float)
        if (p2 - p1) @ np.array([dx, dy]) < 0:
            p1, p2 = p2, p1
        rho = float(p1 @ np.array([nx, ny]))
        t1 = float(p1 @ np.array([dx, dy]))
        t2 = float(p2 @ np.array([dx, dy]))
        items.append({"rho": rho, "t1": min(t1, t2), "t2": max(t1, t2),
                      "len": s["len"]})

    items.sort(key=lambda i: i["rho"])
    offset_tol = max(4.5, 0.55 * thickness)
    clusters: list[list[dict[str, float]]] = []
    for item in items:
        if clusters and abs(item["rho"] - clusters[-1][-1]["rho"]) <= offset_tol:
            clusters[-1].append(item)
        else:
            clusters.append([item])

    merged: list[dict[str, float]] = []
    for cluster in clusters:
        weight = sum(i["len"] for i in cluster) or 1.0
        rho = sum(i["rho"] * i["len"] for i in cluster) / weight
        spans = sorted((i["t1"], i["t2"]) for i in cluster)
        current = list(spans[0])
        spans_out = []
        for a, b in spans[1:]:
            if a - current[1] <= bridge_px:
                current[1] = max(current[1], b)
            else:
                spans_out.append(tuple(current))
                current = [a, b]
        spans_out.append(tuple(current))

        for a, b in spans_out:
            if b - a < min_len_px:
                continue
            px, py = nx * rho, ny * rho
            merged.append({
                "x1": px + dx * a, "y1": py + dy * a,
                "x2": px + dx * b, "y2": py + dy * b,
                "len": b - a,
            })
    return merged


def merge_segments(raw: Iterable[dict[str, float]], thickness: float,
                   bridge_px: float, min_len_px: float) -> list[dict[str, float]]:
    segments = [dict(s) for s in raw if s["len"] > 0]
    if not segments:
        return []
    segments.sort(key=_seg_angle)
    groups: list[list[dict[str, float]]] = []
    for seg in segments:
        placed = False
        for group in groups:
            if _angle_diff(_seg_angle(seg), _seg_angle(group[0])) <= math.radians(3.0):
                group.append(seg)
                placed = True
                break
        if not placed:
            groups.append([seg])

    def mean_angle(group: list[dict[str, float]]) -> float:
        sx = sum(math.cos(2 * _seg_angle(s)) * s["len"] for s in group)
        sy = sum(math.sin(2 * _seg_angle(s)) * s["len"] for s in group)
        return 0.5 * math.atan2(sy, sx) % math.pi

    changed = True
    while changed and len(groups) > 1:
        changed = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if _angle_diff(mean_angle(groups[i]), mean_angle(groups[j])) <= math.radians(3.0):
                    groups[i].extend(groups[j])
                    del groups[j]
                    changed = True
                    break
            if changed:
                break

    out: list[dict[str, float]] = []
    for group in groups:
        out.extend(_merge_group(group, thickness, bridge_px, min_len_px))

    # Drop near-duplicates (including slight-angle corner chords inside thick walls).
    out.sort(key=lambda s: -s["len"])
    rho_tol = max(6.0, 0.70 * thickness)
    kept: list[dict[str, float]] = []
    for seg in out:
        duplicate = False
        for other in kept:
            if _angle_diff(_seg_angle(seg), _seg_angle(other)) > math.radians(10):
                continue
            if _segment_overlap(seg, other, rho_tol=rho_tol) > 0.70:
                duplicate = True
                break
        if not duplicate:
            kept.append(seg)
    return kept


def _segment_overlap(a: dict[str, float], b: dict[str, float],
                     rho_tol: float = 6.0) -> float:
    """Fraction of the shorter segment that lies on the longer one (and close)."""
    ang = _seg_angle(b)
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    pa = [(a["x1"], a["y1"]), (a["x2"], a["y2"])]
    pb = [(b["x1"], b["y1"]), (b["x2"], b["y2"])]
    rho_a = [x * nx + y * ny for x, y in pa]
    rho_b = [x * nx + y * ny for x, y in pb]
    if abs(np.mean(rho_a) - np.mean(rho_b)) > rho_tol:
        return 0.0
    ta = sorted(x * dx + y * dy for x, y in pa)
    tb = sorted(x * dx + y * dy for x, y in pb)
    overlap = max(0.0, min(ta[1], tb[1]) - max(ta[0], tb[0]))
    shorter = min(ta[1] - ta[0], tb[1] - tb[0])
    return overlap / shorter if shorter > 0 else 0.0


# --------------------------------------------------------------------------- #
# Thickness and openings
# --------------------------------------------------------------------------- #
def _sample_thickness(dist: np.ndarray, seg: dict[str, float]) -> float:
    length = seg["len"]
    n = max(3, int(length / 3))
    vals = []
    for i in range(n + 1):
        t = i / n
        x = seg["x1"] + (seg["x2"] - seg["x1"]) * t
        y = seg["y1"] + (seg["y2"] - seg["y1"]) * t
        xi, yi = int(round(x)), int(round(y))
        if 0 <= yi < dist.shape[0] and 0 <= xi < dist.shape[1]:
            d = float(dist[yi, xi])
            if d > 0:
                vals.append(2 * d)
    if not vals:
        return 0.0
    return float(np.median(vals))


def _coverage(mask: np.ndarray, seg: dict[str, float], thickness: float,
              samples: int) -> np.ndarray:
    dx = seg["x2"] - seg["x1"]
    dy = seg["y2"] - seg["y1"]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    reach = max(1.5, thickness * 0.35)
    out = np.zeros(samples, dtype=bool)
    h, w = mask.shape
    for i in range(samples):
        t = (i + 0.5) / samples
        x = seg["x1"] + dx * t
        y = seg["y1"] + dy * t
        hit = False
        for off in (-reach, 0.0, reach):
            xi = int(round(x + nx * off))
            yi = int(round(y + ny * off))
            if 0 <= yi < h and 0 <= xi < w and mask[yi, xi]:
                hit = True
                break
        out[i] = hit
    return out


def _gap_fill_ratio(binary: np.ndarray, seg: dict[str, float], t0: float,
                    t1: float, thickness: float) -> float:
    """Ink density inside an opening. Glazing lines read high; door voids low."""
    dx = seg["x2"] - seg["x1"]
    dy = seg["y2"] - seg["y1"]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    half = max(2.0, thickness * 0.55)
    total = 0
    hits = 0
    steps = max(6, int((t1 - t0) * length / 2))
    across = max(4, int(half * 2 / 2))
    h, w = binary.shape
    for i in range(steps):
        t = t0 + (t1 - t0) * (i + 0.5) / steps
        x = seg["x1"] + dx * t
        y = seg["y1"] + dy * t
        for j in range(across):
            off = -half + 2 * half * (j + 0.5) / across
            xi = int(round(x + nx * off))
            yi = int(round(y + ny * off))
            if 0 <= yi < h and 0 <= xi < w:
                total += 1
                if binary[yi, xi]:
                    hits += 1
    return hits / total if total else 0.0


def _has_door_swing(binary: np.ndarray, seg: dict[str, float], px_per_m: float,
                    width_m: float) -> bool:
    """Detect door swing arc near a gap endpoint.

    Doors are drawn with a quarter-circle arc at the hinge side.
    Returns True only if a clear arc pattern (multiple points forming a curve)
    is found near either end of the gap.
    """
    dx = seg["x2"] - seg["x1"]
    dy = seg["y2"] - seg["y1"]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    h, w = binary.shape
    radius_px = width_m * px_per_m

    for t in (0.0, length):
        cx = seg["x1"] + ux * t
        cy = seg["y1"] + uy * t
        # Count arc points at multiple angles around the endpoint
        arc_points = 0
        for angle in range(0, 91, 10):
            rad = math.radians(angle)
            # Two arc points: one at full radius, one at half radius
            for mult in (0.5, 1.0):
                ax = cx + nx * radius_px * mult * math.cos(rad)
                ay = cy + ny * radius_px * mult * math.sin(rad)
                if 0 <= int(ay) < h and 0 <= int(ax) < w:
                    if binary[int(ay), int(ax)] > 0:
                        arc_points += 1
        # Require multiple arc points to confirm a real swing arc
        if arc_points >= 6:
            return True
    return False


def _has_window_glazing(binary: np.ndarray, seg: dict[str, float],
                        t0: float, t1: float, thickness: float) -> bool:
    """Detect window glazing lines inside a gap.

    Windows have thin lines drawn parallel to the wall, offset on both sides
    of the gap centerline. These represent the window frame/sill in architectural
    drawings. If strokes parallel to the wall are found within the gap band,
    it's a window.
    """
    dx = seg["x2"] - seg["x1"]
    dy = seg["y2"] - seg["y1"]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    h, w = binary.shape
    half = max(2.0, thickness * 0.6)

    # Sample along the gap, looking for ink offset from centerline (glazing lines)
    steps = max(8, int((t1 - t0) * length / 3))
    glazing_hits = 0
    total = 0

    for i in range(steps):
        t = t0 + (t1 - t0) * (i + 0.5) / steps
        cx = seg["x1"] + dx * t
        cy = seg["y1"] + dy * t

        # Check both sides of centerline for glazing lines
        for sign in (-1.0, 1.0):
            off = thickness * 0.28 * sign  # ~28% of wall thickness out from center (~1/4)
            xi = int(round(cx + nx * off))
            yi = int(round(cy + ny * off))
            if 0 <= yi < h and 0 <= xi < w:
                total += 1
                if binary[yi, xi] > 0:
                    glazing_hits += 1

    if total == 0:
        return False
    return (glazing_hits / total) >= 0.15


def find_openings(mask: np.ndarray, binary: np.ndarray, seg: dict[str, float],
                  thickness: float, px_per_m: float) -> list[dict[str, Any]]:
    length_px = seg["len"]
    if length_px < 0.05 * min(mask.shape):
        return []
    samples = max(40, int(length_px / 2))
    cov = _coverage(mask, seg, thickness, samples)
    edge = max(2, int(0.05 * samples))
    cov[:edge] = True
    cov[-edge:] = True

    gaps: list[tuple[int, int]] = []
    start = None
    for i, covered in enumerate(cov):
        if not covered and start is None:
            start = i
        elif covered and start is not None:
            gaps.append((start, i))
            start = None
    if start is not None:
        gaps.append((start, len(cov)))

    openings = []
    for a, b in gaps:
        t0, t1 = a / samples, b / samples
        width_m = (t1 - t0) * length_px / px_per_m
        if width_m < 0.6 or width_m > 3.6:
            continue
        fill = _gap_fill_ratio(binary, seg, t0, t1, thickness)

        # Separate detection for doors vs windows
        has_swing = _has_door_swing(binary, seg, px_per_m, width_m)
        has_glazing = _has_window_glazing(binary, seg, t0, t1, thickness)

        # Window: clear glazing lines parallel to wall inside the gap
        if has_glazing and not has_swing:
            kind, confidence = "window", min(0.95, 0.70 + fill * 0.1)
        # Door: swing arc at hinge end
        elif has_swing and not has_glazing:
            kind, confidence = "door", min(0.95, 0.70 + fill * 0.1)
        # Both detected: prefer window if glazing is strong, door otherwise
        elif has_glazing and has_swing:
            if fill >= 0.25:
                kind, confidence = "window", min(0.9, 0.60 + fill * 0.1)
            else:
                kind, confidence = "door", min(0.9, 0.60 + fill * 0.1)
        # Neither: default to door
        else:
            kind, confidence = "door", 0.62

        openings.append({
            "type": kind,
            "offset_m": round(t0 * length_px / px_per_m, 3),
            "width_m": round(width_m, 3),
            "fill_ratio": round(fill, 3),
            "confidence": round(confidence, 2),
        })
    return openings


def _extract_walls_from_mask(
    mask: np.ndarray,
    openings_bin: np.ndarray,
    dist: np.ndarray,
    global_thickness: float,
    ppm: float,
    scale: float,
    bridge_openings: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """Run Hough -> merge -> filter -> openings at a given working ``ppm``."""
    h, w = mask.shape
    dyn = _get_dynamic_params(h, w)
    thresh_ppm = min(ppm, 220.0)
    capped_len_ppm = min(ppm, DETECT_PPM_CAP)

    min_len = max(18.0, 0.45 * capped_len_ppm, dyn["min_len_factor"])
    min_len = min(min_len, min(h, w) / 4)
    max_gap = max(3.0, 0.06 * capped_len_ppm, dyn["max_gap_factor"])

    mask_density = float(np.count_nonzero(mask)) / mask.size
    hough_threshold = max(
        24, int(0.35 * min_len), int(40 * mask_density), int(dyn["hough_threshold_factor"])
    )

    lines = cv2.HoughLinesP(
        mask, 1, np.pi / 720,
        threshold=hough_threshold,
        minLineLength=int(min_len),
        maxLineGap=int(max_gap),
    )
    raw = []
    if lines is not None:
        for line in np.asarray(lines).reshape(-1, 4):
            x1, y1, x2, y2 = map(float, line)
            length = math.hypot(x2 - x1, y2 - y1)
            if length >= min_len:
                raw.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "len": length})

    if bridge_openings:
        bridge = max(2.6 * thresh_ppm, min_len)
        bridge = min(bridge, dyn["bridge_cap"])
    else:
        bridge = min_len / 4

    merged = merge_segments(raw, global_thickness, bridge, min_len)

    walls_full: list[dict[str, Any]] = []
    walls_work: list[dict[str, Any]] = []
    for seg in merged:
        thick = _sample_thickness(dist, seg) or global_thickness
        thick = float(np.clip(thick, 1.5, 0.6 * ppm))
        length_m = seg["len"] / ppm
        thickness_m = thick / ppm
        if thickness_m < 0.05 or (length_m < 1.2 and thickness_m < 0.06):
            continue
        if length_m < 0.3:
            continue
        cov = float(_coverage(mask, seg, thick, 60).mean())
        ang = _seg_angle(seg)
        ortho_dist = min(ang, abs(ang - math.pi / 2), abs(ang - math.pi))
        # Reject accidental bridges across empty room space or stray non-ortho clutter.
        if cov < (0.40 if ortho_dist < math.radians(5) else 0.72):
            continue
        confidence = float(np.clip(0.45 + 0.5 * cov, 0.2, 0.95))
        openings = find_openings(mask, openings_bin, seg, thick, ppm)
        walls_work.append({
            "x1": seg["x1"], "y1": seg["y1"],
            "x2": seg["x2"], "y2": seg["y2"],
            "thickness_px": thick,
            "openings": openings,
        })
        walls_full.append({
            "x1": seg["x1"] / scale, "y1": seg["y1"] / scale,
            "x2": seg["x2"] / scale, "y2": seg["y2"] / scale,
            "thickness_px": thick / scale,
            "thickness_m": thickness_m,
            "confidence": round(confidence, 2),
            "source": "auto",
            "openings": openings,
        })
    return walls_full, walls_work, len(raw)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def detect_walls(
    gray: np.ndarray,
    px_per_m: float,
    detect_diagonals: bool = True,
    bridge_openings: bool = True,
    auto_scale: bool = False,
    pdf_text: str | None = None,
) -> dict[str, Any]:
    gray = to_gray(gray)
    h, w = gray.shape
    scale = min(1.0, MAX_WORK_EDGE / max(h, w))
    if scale < 1.0:
        work = cv2.resize(
            gray, (int(round(w * scale)), int(round(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        work = gray

    wall_src, openings_bin = _binarize_pair(work)
    init_ppm = px_per_m * scale if px_per_m > 0 else 0.0
    mask = build_wall_mask(wall_src, init_ppm, detect_diagonals)

    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    nonzero = dist[dist > 0]

    detection_scale = "user" if px_per_m > 0 else "default"
    if auto_scale and px_per_m <= 0:
        from .dynamic_scale import estimate_scale_from_mask

        est_ppm, detection_scale = estimate_scale_from_mask(
            mask, dist=dist, pdf_text=pdf_text
        )
        ppm = est_ppm * scale
        # The initial mask uses image-size thresholds because the drawing scale
        # is not known yet. Rebuild it with the estimate before extracting walls.
        mask = build_wall_mask(wall_src, ppm, detect_diagonals)
        dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
        nonzero = dist[dist > 0]
    else:
        ppm = (px_per_m if px_per_m > 0 else 100.0) * scale

    global_thickness = float(2 * np.percentile(nonzero, 90)) if nonzero.size else 0.0
    global_thickness = float(np.clip(global_thickness, 2.0, 0.5 * ppm))

    walls, walls_work, candidate_count = _extract_walls_from_mask(
        mask, openings_bin, dist, global_thickness, ppm, scale, bridge_openings
    )

    # Second pass when auto-scaling: refine scale using extracted walls and door gaps.
    if auto_scale and px_per_m <= 0 and walls_work:
        from .dynamic_scale import estimate_scale_from_mask

        door_widths_px = [
            op["width_m"] * ppm
            for wl in walls_work
            for op in wl.get("openings", [])
            if op["type"] == "door"
        ]
        # Pass full-scale walls/doors to pdf_text or work-scale consistently:
        # Both mask and walls_work are in work coordinates, so result is work px/m.
        refined_work_ppm, detection_scale = estimate_scale_from_mask(
            mask, dist=dist, walls=walls_work,
            door_widths_px=door_widths_px, pdf_text=pdf_text,
        )
        if abs(refined_work_ppm - ppm) / max(1.0, ppm) > 0.06:
            ppm = refined_work_ppm
            mask = build_wall_mask(wall_src, ppm, detect_diagonals)
            dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
            nonzero = dist[dist > 0]
            global_thickness = float(2 * np.percentile(nonzero, 90)) if nonzero.size else 0.0
            global_thickness = float(np.clip(global_thickness, 2.0, 0.5 * ppm))
            walls, walls_work, candidate_count = _extract_walls_from_mask(
                mask, openings_bin, dist, global_thickness, ppm, scale, bridge_openings
            )

    walls.sort(key=lambda s: (round(min(s["y1"], s["y2"]) / 20), min(s["x1"], s["x2"])))

    result: dict[str, Any] = {
        "walls": walls,
        "mask": mask,
        "binary": openings_bin,
        "scale": scale,
        "px_per_m_work": ppm,
        "global_thickness_px": global_thickness / scale,
        "stats": {
            "candidate_lines": candidate_count,
            "merged_walls": len(walls),
        },
    }

    if auto_scale and px_per_m <= 0:
        result["scale_source"] = detection_scale
        result["estimated_ppm"] = round(ppm / scale, 2)

    return result
