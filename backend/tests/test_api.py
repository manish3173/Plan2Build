from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.export_service import IFC_AVAILABLE

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "sample_apartment.png"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def sample(client):
    data = SAMPLE.read_bytes()
    response = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["project"]["id"]
    processed = client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    assert processed.status_code == 200, processed.text
    return processed.json()


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert "ifc" in body
    assert "ocr" in body


def test_sample_pipeline(sample):
    geometry = sample["geometry"]
    stats = geometry["stats"]
    assert stats["walls"] == 9
    assert stats["rooms"] == 6
    assert stats["doors"] == 11
    assert stats["windows"] == 0
    assert stats["total_floor_area_m2"] == pytest.approx(88.0, abs=1.0)
    assert geometry["calibration"]["calibrated"] is True
    assert geometry["bounds"]["width_m"] == pytest.approx(11.0, abs=0.4)


def test_sample_rooms_are_valid_and_match_areas(sample):
    rooms = sample["geometry"]["rooms"]
    assert all(room["valid"] for room in rooms)
    assert all(room["area_m2"] > 1.5 for room in rooms)
    areas = sorted(room["area_m2"] for room in rooms)
    expected = sorted([34.32, 13.2, 11.44, 10.56, 8.96, 9.52])
    for got, want in zip(areas, expected):
        assert got == pytest.approx(want, abs=0.3)


def test_sample_has_floor_slab(sample):
    assert len(sample["geometry"]["slabs"]) >= 1
    assert len(sample["geometry"]["slabs"][0]) >= 3


def test_overlay_renders(sample, client):
    project_id = sample["project"]["id"]
    response = client.get(f"/api/projects/{project_id}/overlay.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert len(response.content) > 10_000


def test_page_image_served(sample, client):
    project_id = sample["project"]["id"]
    response = client.get(f"/api/projects/{project_id}/page/0.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"


def test_upload_png_and_process(client):
    data = SAMPLE.read_bytes()
    response = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Uploaded plan"},
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["project"]["id"]
    assert response.json()["project"]["source"]["width"] == 1280

    processed = client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    assert processed.status_code == 200, processed.text
    assert processed.json()["geometry"]["stats"]["walls"] == 9


def test_upload_rejects_unknown_type(client):
    response = client.post(
        "/api/projects",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_upload_rejects_corrupt_image(client):
    response = client.post(
        "/api/projects",
        files={"file": ("broken.png", b"not an image", "image/png")},
    )
    assert response.status_code == 400


def test_calibration_rescales_areas(client):
    data = SAMPLE.read_bytes()
    created = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    ).json()
    project_id = created["project"]["id"]
    client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    bundle = client.get(f"/api/projects/{project_id}").json()
    before = bundle["geometry"]["stats"]["total_floor_area_m2"]

    response = client.post(
        f"/api/projects/{project_id}/calibration", json={"px_per_m": 200.0}
    )
    assert response.status_code == 200
    after = response.json()["geometry"]["stats"]["total_floor_area_m2"]
    # Doubling px/m quarters the area.
    assert after == pytest.approx(before / 4, rel=0.01)
    assert response.json()["geometry"]["calibration"]["source"] == "manual"


def test_calibration_from_reference_points(client):
    data = SAMPLE.read_bytes()
    created = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    ).json()
    project_id = created["project"]["id"]
    client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    response = client.post(
        f"/api/projects/{project_id}/calibration",
        json={"p1": [90, 90], "p2": [1190, 90], "length_m": 11.0},
    )
    assert response.status_code == 200
    assert response.json()["geometry"]["calibration"]["px_per_m"] == pytest.approx(100.0, abs=0.1)


def test_room_rename_and_opening_type(client):
    data = SAMPLE.read_bytes()
    created = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    ).json()
    project_id = created["project"]["id"]
    client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    bundle = client.get(f"/api/projects/{project_id}").json()
    room = bundle["geometry"]["rooms"][0]
    renamed = client.patch(
        f"/api/projects/{project_id}/rooms/{room['id']}",
        json={"name": "Living Room"},
    )
    assert renamed.status_code == 200
    assert any(r["name"] == "Living Room" for r in renamed.json()["geometry"]["rooms"])

    wall = next(w for w in bundle["geometry"]["walls"] if w["openings"])
    opening = wall["openings"][0]
    changed = client.patch(
        f"/api/projects/{project_id}/openings/{opening['id']}",
        json={"type": "window", "width_m": 1.4},
    )
    assert changed.status_code == 200
    updated = next(w for w in changed.json()["geometry"]["walls"] if w["id"] == wall["id"])
    target = next(o for o in updated["openings"] if o["id"] == opening["id"])
    assert target["type"] == "window"
    assert target["width_m"] == pytest.approx(1.4)


def test_create_and_delete_room(client):
    data = SAMPLE.read_bytes()
    created = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    ).json()
    project_id = created["project"]["id"]
    client.post(f"/api/projects/{project_id}/process", json={"px_per_m": 100})
    bundle = client.get(f"/api/projects/{project_id}").json()
    before = bundle["geometry"]["stats"]["rooms"]

    polygon = [[200, 200], [500, 200], [500, 500], [200, 500]]
    response = client.post(
        f"/api/projects/{project_id}/rooms",
        json={"polygon_px": polygon, "name": "Drawn room"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["geometry"]["stats"]["rooms"] == before + 1
    added = next(r for r in body["geometry"]["rooms"] if r["name"] == "Drawn room")
    assert added["source"] == "manual"
    assert added["area_m2"] == pytest.approx(9.0, abs=0.1)

    deleted = client.delete(f"/api/projects/{project_id}/rooms/{added['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["geometry"]["stats"]["rooms"] == before


def test_create_room_rejects_degenerate_polygon(client, sample):
    project_id = sample["project"]["id"]
    response = client.post(
        f"/api/projects/{project_id}/rooms",
        json={"polygon_px": [[100, 100], [200, 100], [300, 100]]},
    )
    assert response.status_code == 400


def test_export_json(client, sample):
    project_id = sample["project"]["id"]
    response = client.get(f"/api/projects/{project_id}/export.json")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert response.json()["units"] == "m"


@pytest.mark.skipif(not IFC_AVAILABLE, reason="IfcOpenShell not installed")
def test_export_ifc(client, sample):
    project_id = sample["project"]["id"]
    response = client.get(f"/api/export/ifc/{project_id}")
    assert response.status_code == 200
    assert response.content.startswith(b"ISO-10303-21")
    assert b"IFCWALL" in response.content


def test_missing_project_is_404(client):
    assert client.get("/api/projects/doesnotexist").status_code == 404
    assert client.get("/api/projects/..%2F..%2Fetc").status_code == 404


def test_delete_project(client):
    data = SAMPLE.read_bytes()
    created = client.post(
        "/api/projects",
        files={"file": ("plan.png", data, "image/png")},
        data={"name": "Sample Apartment"},
    ).json()
    project_id = created["project"]["id"]
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert client.get(f"/api/projects/{project_id}").status_code == 404
