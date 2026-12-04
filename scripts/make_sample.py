"""Generate the bundled sample floor plan and its ground-truth geometry.

The plan is drawn to a known scale (100 px = 1 m), so the geometry produced by
the detector can be compared against exact areas. Run with:

    python scripts/make_sample.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PX_PER_M = 100
MARGIN = 90
WIDTH_M = 11.0
HEIGHT_M = 8.0
OUTER_T = 0.23
INNER_T = 0.12
IMG_W = int(WIDTH_M * PX_PER_M) + MARGIN * 2
IMG_H = int(HEIGHT_M * PX_PER_M) + MARGIN * 2

OUT = Path(__file__).resolve().parent.parent / "samples"
FONT_PATH = "/System/Library/Fonts/Helvetica.ttc"


def font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def px(v: float) -> float:
    return v * PX_PER_M


def rect(draw: ImageDraw.ImageDraw, x1, y1, x2, y2, fill="black") -> None:
    draw.rectangle(
        [MARGIN + min(x1, x2), MARGIN + min(y1, y2),
         MARGIN + max(x1, x2), MARGIN + max(y1, y2)],
        fill=fill,
    )


def wall(draw, x1, y1, x2, y2, thickness_m, openings=()) -> None:
    """Draw a wall as a filled rectangle, split around openings.

    openings are (distance_from_start_m, width_m, kind).
    """
    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    ux, uy = (x2 - x1) / length, (y2 - y1) / length
    t = thickness_m

    spans = []
    cursor = 0.0
    for start_m, width_m, _kind in sorted(openings):
        spans.append((cursor, start_m))
        cursor = start_m + width_m
    spans.append((cursor, length))

    for a, b in spans:
        if b - a < 1e-6:
            continue
        ax, ay = x1 + ux * a, y1 + uy * a
        bx, by = x1 + ux * b, y1 + uy * b
        nx, ny = -uy * t / 2, ux * t / 2
        pts = [(ax - nx, ay - ny), (bx - nx, by - ny),
               (bx + nx, by + ny), (ax + nx, ay + ny)]
        draw.polygon([(MARGIN + px(x), MARGIN + px(y)) for x, y in pts], fill="black")

    for start_m, width_m, kind in openings:
        ax, ay = x1 + ux * start_m, y1 + uy * start_m
        bx, by = x1 + ux * (start_m + width_m), y1 + uy * (start_m + width_m)
        if kind == "window":
            for sign in (-1, 1):
                nx, ny = -uy * (t / 4) * sign, ux * (t / 4) * sign
                draw.line(
                    [(MARGIN + px(ax + nx), MARGIN + px(ay + ny)),
                     (MARGIN + px(bx + nx), MARGIN + px(by + ny))],
                    fill="black", width=2,
                )
        elif kind == "door":
            hinge = (ax, ay)
            radius = width_m
            draw.line(
                [(MARGIN + px(hinge[0]), MARGIN + px(hinge[1])),
                 (MARGIN + px(hinge[0] - uy * radius), MARGIN + px(hinge[1] + ux * radius))],
                fill="black", width=2,
            )
            box = [MARGIN + px(hinge[0] - radius), MARGIN + px(hinge[1] - radius),
                   MARGIN + px(hinge[0] + radius), MARGIN + px(hinge[1] + radius)]
            start_angle = 0
            draw.arc(box, start_angle, 90, fill="black", width=2)


def dimension(draw, x1, y1, x2, y2, label, offset=0) -> None:
    draw.line([x1, y1, x2, y2], fill="#555555", width=1)
    for (cx, cy) in ((x1, y1), (x2, y2)):
        draw.line([cx - 4, cy - 4, cx + 4, cy + 4], fill="#555555", width=1)
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    draw.text((mx - 20, my + 4 + offset), label, fill="#333333", font=font(18))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (IMG_W, IMG_H), "white")
    draw = ImageDraw.Draw(img)
    o = MARGIN

    wall(draw, 0, 0, 11, 0, OUTER_T, [(1.5, 2.4, "window"), (7.8, 2.4, "window")])
    wall(draw, 11, 0, 11, 8, OUTER_T, [(3.6, 1.8, "window")])
    wall(draw, 11, 8, 0, 8, OUTER_T, [(5.0, 0.9, "door"), (1.0, 2.4, "window")])
    wall(draw, 0, 8, 0, 0, OUTER_T, [(4.7, 1.8, "window")])

    wall(draw, 6.6, 0, 6.6, 8, INNER_T, [(2.0, 0.9, "door")])
    wall(draw, 6.6, 3.0, 11, 3.0, INNER_T, [(2.4, 0.9, "door")])
    wall(draw, 6.6, 5.6, 11, 5.6, INNER_T, [(1.0, 0.9, "door")])
    wall(draw, 0, 5.2, 6.6, 5.2, INNER_T, [(4.5, 0.9, "door")])
    wall(draw, 3.2, 5.2, 3.2, 8, INNER_T, [(1.2, 0.9, "door")])

    label_font = font(22)
    rooms = [
        ("LIVING", 3.3, 2.4, "34.3 m²"),
        ("KITCHEN", 8.8, 1.4, "13.2 m²"),
        ("BEDROOM 1", 8.8, 4.2, "11.4 m²"),
        ("BEDROOM 2", 8.8, 6.7, "10.6 m²"),
        ("BATH", 1.6, 6.6, "9.0 m²"),
        ("HALL", 4.9, 6.6, "9.5 m²"),
    ]
    for name, x, y, area in rooms:
        draw.text((o + px(x) - 34, o + px(y) - 12), name, fill="#777777", font=label_font)
        draw.text((o + px(x) - 20, o + px(y) + 16), area, fill="#999999", font=font(16))

    dimension(draw, o, o - 34, o + px(11), o - 34, "11000")
    dimension(draw, o - 34, o, o - 34, o + px(8), "8000", offset=-8)

    draw.rectangle([o, o + px(8) + 20, o + 300, o + px(8) + 60], outline="#cccccc")
    draw.text((o + 10, o + px(8) + 28), "SAMPLE APARTMENT — 11.0 × 8.0 m", fill="#555555", font=font(15))

    out_path = OUT / "sample_apartment.png"
    img.save(out_path)

    truth = {
        "name": "Sample Apartment",
        "image": out_path.name,
        "px_per_m": PX_PER_M,
        "image_size": [IMG_W, IMG_H],
        "origin_px": [MARGIN, MARGIN],
        "rooms": [
            {"name": "Living Room", "rect_m": [0, 0, 6.6, 5.2], "area_m2": 34.32},
            {"name": "Kitchen", "rect_m": [6.6, 0, 11, 3.0], "area_m2": 13.2},
            {"name": "Bedroom 1", "rect_m": [6.6, 3.0, 11, 5.6], "area_m2": 11.44},
            {"name": "Bedroom 2", "rect_m": [6.6, 5.6, 11, 8.0], "area_m2": 10.56},
            {"name": "Bathroom", "rect_m": [0, 5.2, 3.2, 8.0], "area_m2": 8.96},
            {"name": "Hall", "rect_m": [3.2, 5.2, 6.6, 8.0], "area_m2": 9.52},
        ],
        "doors": 6,
        "windows": 5,
        "notes": "Generated at exactly 100 px per metre; areas measured to wall centre-lines.",
    }
    (OUT / "sample_ground_truth.json").write_text(json.dumps(truth, indent=2))
    print(f"wrote {out_path} ({IMG_W}x{IMG_H})")


if __name__ == "__main__":
    main()
