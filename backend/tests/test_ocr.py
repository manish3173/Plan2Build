from __future__ import annotations

from backend.app.services import ocr, pipeline, plan_text


def test_ocr_status_reports_missing_tesseract(monkeypatch):
    monkeypatch.setattr(ocr.shutil, "which", lambda _: None)

    assert ocr.ocr_status() == {
        "available": False,
        "reason": "Tesseract executable not found on PATH",
    }


def test_recognize_page_groups_words_and_positions(monkeypatch):
    monkeypatch.setattr(ocr, "ocr_status", lambda: {"available": True})
    monkeypatch.setattr(
        ocr.pytesseract,
        "image_to_data",
        lambda *_args, **_kwargs: {
            "text": ["BED", "ROOM", "noise"],
            "conf": ["90", "80", "10"],
            "block_num": [1, 1, 1],
            "par_num": [1, 1, 1],
            "line_num": [1, 1, 2],
            "left": [10, 40, 100],
            "top": [20, 20, 100],
            "width": [25, 30, 20],
            "height": [10, 10, 10],
        },
    )

    result = ocr.recognize_page(None)

    assert result["text"] == "BED ROOM"
    assert result["lines"] == [
        {"text": "BED ROOM", "confidence": 85, "center": [40, 25]}
    ]


def test_room_names_use_high_confidence_labels_inside_room():
    rooms = [
        {
            "polygon_px": [[0, 0], [100, 0], [100, 100], [0, 100]],
            "name": "Room 1",
        },
        {
            "polygon_px": [[100, 0], [200, 0], [200, 100], [100, 100]],
            "name": "Room 2",
        },
    ]
    lines = [
        {"text": "BED ROOM 12 x 11", "confidence": 80, "center": [50, 50]},
        {"text": "KITCHEN", "confidence": 25, "center": [150, 50]},
        {"text": "BATH", "confidence": 90, "center": [250, 50]},
    ]

    ocr.name_rooms(rooms, lines)

    assert [room["name"] for room in rooms] == ["Bedroom", "Room 2"]


def test_small_room_dimensions_do_not_set_building_scale():
    assert ocr.footprint_hint("BED ROOM 12 x 11\nKITCHEN 10 x 9") is None
    assert ocr.footprint_hint("OVERALL 30 x 45") == "OVERALL 30 x 45"


def test_footprint_parser_accepts_architectural_foot_marks():
    footprint = plan_text.parse_footprint("OVERALL 30' x 45'")

    assert footprint is not None
    assert footprint["width_ft"] == 30
    assert footprint["depth_ft"] == 45


def test_window_label_filter_ignores_non_window_text():
    assert ocr._is_window_label("W1")
    assert ocr._is_window_label("Ww")
    assert not ocr._is_window_label("WC")
    assert not ocr._is_window_label("WIDE")


def test_ocr_footprint_fills_in_when_pdf_text_has_no_footprint(monkeypatch):
    monkeypatch.setattr(ocr, "footprint_hint", lambda _text: "OVERALL 30 x 45")

    assert pipeline._scale_hint_text("BEDROOM 1\nKITCHEN", "OVERALL 30 x 45") == (
        "OVERALL 30 x 45"
    )
    assert pipeline._scale_hint_text("OVERALL 28 x 42", "OVERALL 30 x 45") == (
        "OVERALL 28 x 42"
    )


def test_window_labels_reclassify_or_add_openings():
    walls = [{
        "x1": 0,
        "y1": 200,
        "x2": 400,
        "y2": 200,
        "openings": [{
            "type": "door",
            "offset_m": 0.8,
            "width_m": 0.4,
        }],
    }]
    markers = [
        {"text": "W", "confidence": 80, "center": [100, 205]},
        {"text": "W1", "confidence": 75, "center": [300, 205]},
    ]

    changed = ocr.apply_window_markers(walls, markers, 100, (400, 400))

    assert changed == 2
    assert [opening["type"] for opening in walls[0]["openings"]] == [
        "window",
        "window",
    ]
    assert walls[0]["openings"][1]["offset_m"] == 2.4
    assert walls[0]["openings"][1]["width_m"] == 1.2
