from __future__ import annotations

import math

import pytest

from backend.app.services.area_calculator import (
    polygon_area,
    polygon_centroid,
    polygon_is_simple,
    polygon_perimeter,
    wall_length,
)


def test_rectangle_area_and_perimeter():
    rect = [[0, 0], [6.6, 0], [6.6, 5.2], [0, 5.2]]
    assert polygon_area(rect) == pytest.approx(34.32)
    assert polygon_perimeter(rect) == pytest.approx(23.6)


def test_area_is_orientation_independent():
    cw = [[0, 0], [0, 2], [3, 2], [3, 0]]
    ccw = list(reversed(cw))
    assert polygon_area(cw) == pytest.approx(6.0)
    assert polygon_area(ccw) == pytest.approx(6.0)


def test_centroid_of_rectangle():
    rect = [[0, 0], [4, 0], [4, 2], [0, 2]]
    cx, cy = polygon_centroid(rect)
    assert cx == pytest.approx(2.0)
    assert cy == pytest.approx(1.0)


def test_self_intersection_detected():
    bowtie = [[0, 0], [2, 2], [2, 0], [0, 2]]
    assert polygon_is_simple(bowtie) is False
    assert polygon_is_simple([[0, 0], [2, 0], [2, 2], [0, 2]]) is True


def test_wall_length():
    assert wall_length(0, 0, 3, 4) == pytest.approx(5.0)


def test_polygon_with_too_few_points_is_zero():
    assert polygon_area([[0, 0], [1, 1]]) == 0.0
    assert math.isclose(polygon_perimeter([[0, 0], [3, 4]]), 10.0)
