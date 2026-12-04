"""Read real-world size hints that are printed on a plan.

Architectural sheets usually state the overall footprint (``22x35``) or a
scale bar. When the source is a PDF with a text layer we can read those values
without OCR and use them to turn a pixel measurement into metres. Raster plans
have no text layer, so this module simply finds nothing and the caller falls
back to an estimate that is clearly labelled.
"""

from __future__ import annotations

import re

FT_TO_M = 0.3048
INCH_TO_M = 0.0254

# "22x35", "22 x 35", "22×35" — optionally followed by "(770 sq ft)".
_FOOTPRINT = re.compile(
    r"(?P<w>\d{1,3}(?:\.\d+)?)\s*(?:['’′]|\s*(?:ft\b|feet\b))?"
    r"\s*[xX×]\s*(?P<h>\d{1,3}(?:\.\d+)?)"
    r"\s*(?:['’′]|\s*(?:ft\b|feet\b))?"
    r"(?:\s*\(?\s*(?P<area>\d{2,6})\s*sq\.?\s*f(?:ee)?t)?",
    re.IGNORECASE,
)

# "22'", "22'-6"", "22 ft", "22 feet"
_FEET = re.compile(r"(?P<ft>\d{1,3})\s*(?:'|’|ft\b|feet\b)", re.IGNORECASE)


def parse_footprint(text: str) -> dict[str, float] | None:
    """Return the most plausible overall width/depth in metres, or ``None``.

    The first ``WxH`` pair on the sheet is normally the title-block footprint.
    Very small or very large pairs (door schedules, sheet sizes) are ignored.
    """
    if not text:
        return None
    for match in _FOOTPRINT.finditer(text):
        width_ft = float(match.group("w"))
        depth_ft = float(match.group("h"))
        if not (5 <= width_ft <= 400 and 5 <= depth_ft <= 400):
            continue
        # A footprint should be a building, not a paper size.
        if width_ft < 8 or depth_ft < 8:
            continue
        return {
            "width_m": round(width_ft * FT_TO_M, 3),
            "depth_m": round(depth_ft * FT_TO_M, 3),
            "width_ft": width_ft,
            "depth_ft": depth_ft,
            "source": "title",
        }
    return None


def parse_feet(text: str) -> list[float]:
    """All ``N'`` measurements on a sheet, in feet."""
    if not text:
        return []
    values = []
    for match in _FEET.finditer(text):
        value = float(match.group("ft"))
        if 1 <= value <= 400:
            values.append(value)
    return values


def estimate_px_per_m(
    width_px: float,
    height_px: float,
    footprint: dict[str, float] | None,
) -> float | None:
    """Estimate px/m from a pixel bounding box and a known footprint.

    Both axes are used and the median is taken, so a dimension line or margin
    inflating one side does not dominate the result.
    """
    if not footprint or width_px <= 0 or height_px <= 0:
        return None
    estimates = [
        width_px / footprint["width_m"],
        height_px / footprint["depth_m"],
    ]
    estimates.sort()
    ppm = estimates[len(estimates) // 2]
    if not (5 <= ppm <= 5000):
        return None
    return round(float(ppm), 2)
