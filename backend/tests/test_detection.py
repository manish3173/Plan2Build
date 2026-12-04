from __future__ import annotations

from pathlib import Path

import cv2
import pytest

from backend.app.services.room_detector import rooms_from_centrelines
from backend.app.services import wall_detector
from backend.app.services.geometry_builder import build_geometry
from backend.app.services.pipeline import geometry_payload
from backend.app.services.wall_detector import detect_walls

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "sample_apartment.png"


@pytest.fixture(scope="module")
def detection():
    image = cv2.imread(str(SAMPLE), cv2.IMREAD_GRAYSCALE)
    assert image is not None, "sample plan missing; run scripts/make_sample.py"
    return detect_walls(image, 100.0)


def test_detects_nine_walls(detection):
    assert len(detection["walls"]) == 9


def test_wall_thickness_plausible(detection):
    for wall in detection["walls"]:
        assert 0.08 <= wall["thickness_m"] <= 0.30


def test_openings_classified(detection):
    doors = [o for w in detection["walls"] for o in w["openings"] if o["type"] == "door"]
    windows = [o for w in detection["walls"] for o in w["openings"] if o["type"] == "window"]
    assert len(doors) == 11
    assert len(windows) == 0
    for opening in doors + windows:
        assert 0.5 <= opening["width_m"] <= 3.6


def test_geometry_payload_handles_room_without_id():
    payload = geometry_payload({
        "id": "project-1",
        "name": "Plan",
        "source": {"width": 100, "height": 100},
        "calibration": {"px_per_m": 50},
        "rooms": [{
            "name": "Living Room",
            "polygon_px": [[0, 0], [100, 0], [100, 100], [0, 100]],
        }],
    })

    assert payload["rooms"][0]["id"] == "R1"
    assert payload["rooms"][0]["name"] == "Living Room"


def test_auto_scale_rebuilds_wall_mask_at_estimated_scale(monkeypatch):
    image = cv2.imread(str(SAMPLE), cv2.IMREAD_GRAYSCALE)
    assert image is not None, "sample plan missing; run scripts/make_sample.py"

    original_build_wall_mask = wall_detector.build_wall_mask
    mask_scales = []

    def record_mask_scale(binary, px_per_m, diagonals=True):
        mask_scales.append(px_per_m)
        return original_build_wall_mask(binary, px_per_m, diagonals)

    monkeypatch.setattr(wall_detector, "build_wall_mask", record_mask_scale)
    result = wall_detector.detect_walls(image, -1, auto_scale=True)
    ppm = result["px_per_m_work"] / result["scale"]
    geometry = build_geometry(
        result, image.shape[1], image.shape[0], ppm, 1.5, 3.0,
        dynamic_scaling=True,
    )

    assert mask_scales[0] == 0
    assert any(scale == pytest.approx(ppm) for scale in mask_scales[1:])
    assert geometry["meta"]["stats"]["rooms"] == 6
    assert geometry["meta"]["stats"]["total_floor_area_m2"] == pytest.approx(88.0, abs=1.0)


def test_room_faces_match_ground_truth(detection):
    walls_m = []
    for wall in detection["walls"]:
        walls_m.append({
            "x1": (wall["x1"] - 640) / 100.0,
            "z1": (wall["y1"] - 490) / 100.0,
            "x2": (wall["x2"] - 640) / 100.0,
            "z2": (wall["y2"] - 490) / 100.0,
            "thickness": wall["thickness_m"],
        })
    rooms = rooms_from_centrelines(walls_m, 100.0, 1280, 980, 1.5)
    areas = sorted(r["area_m2"] for r in rooms)
    expected = sorted([34.32, 13.2, 11.44, 10.56, 8.96, 9.52])
    assert len(areas) == 6
    for got, want in zip(areas, expected):
        assert got == pytest.approx(want, abs=0.25)


def test_blank_image_yields_no_walls():
    import numpy as np

    blank = np.full((800, 1000), 255, dtype=np.uint8)
    result = detect_walls(blank, 100.0)
    assert result["walls"] == []


def test_different_layout_and_scale_generalises():
    """A plan that shares no coordinates or scale with the sample must still be
    read. This guards against tuning the pipeline to one fixture."""
    import numpy as np

    from backend.app.services.geometry_builder import build_geometry

    image = np.full((700, 900), 255, dtype=np.uint8)
    thickness = 10

    def hline(x1, x2, y, gaps=()):
        segments = [(x1, x2)]
        for g0, g1 in gaps:
            nxt = []
            for a, b in segments:
                if g1 <= a or g0 >= b:
                    nxt.append((a, b))
                    continue
                if a < g0:
                    nxt.append((a, g0))
                if g1 < b:
                    nxt.append((g1, b))
            segments = nxt
        for a, b in segments:
            cv2.rectangle(image, (a, y - thickness // 2), (b, y + thickness // 2), 0, -1)

    def vline(y1, y2, x, gaps=()):
        segments = [(y1, y2)]
        for g0, g1 in gaps:
            nxt = []
            for a, b in segments:
                if g1 <= a or g0 >= b:
                    nxt.append((a, b))
                    continue
                if a < g0:
                    nxt.append((a, g0))
                if g1 < b:
                    nxt.append((g1, b))
            segments = nxt
        for a, b in segments:
            cv2.rectangle(image, (x - thickness // 2, a), (x + thickness // 2, b), 0, -1)

    hline(60, 840, 60)
    hline(60, 840, 640, gaps=[(380, 440)])
    vline(60, 640, 60)
    vline(60, 640, 840, gaps=[(250, 310)])
    vline(60, 640, 450, gaps=[(300, 360), (520, 580)])
    hline(60, 450, 360, gaps=[(200, 260)])
    hline(450, 840, 360, gaps=[(600, 660)])

    # 60 px/m is a deliberately different scale from the 100 px/m sample.
    detection = detect_walls(image, 60.0)
    geometry = build_geometry(detection, image.shape[1], image.shape[0], 60.0, 1.5, 3.0)

    assert geometry["meta"]["stats"]["walls"] >= 6
    assert geometry["meta"]["stats"]["rooms"] == 4
    assert geometry["meta"]["stats"]["doors"] >= 5
    assert geometry["meta"]["stats"]["total_floor_area_m2"] > 100
    assert geometry["meta"]["stats"]["room_method"] == "centreline_faces"
