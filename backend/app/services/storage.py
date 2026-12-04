from __future__ import annotations

import json
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import PROJECTS_DIR, ensure_dirs

_lock = threading.RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ProjectStore:
    """Filesystem-backed project store.

    Each project is a directory with the original upload, rendered page images,
    and a project.json document. A process-wide lock keeps read/modify/write
    cycles consistent; this is a single-user local tool, not a web service.
    """

    def __init__(self, root: Path = PROJECTS_DIR) -> None:
        self.root = root
        ensure_dirs()

    # ------------------------------------------------------------------ paths
    def project_dir(self, project_id: str) -> Path:
        safe = "".join(c for c in project_id if c.isalnum() or c in "-_")
        if safe != project_id or not safe:
            raise ValueError("invalid project id")
        return self.root / safe

    def doc_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "project.json"

    def page_path(self, project_id: str, page: int) -> Path:
        return self.project_dir(project_id) / f"page-{page}.png"

    def overlay_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "overlay.png"

    # ------------------------------------------------------------------- crud
    def create(self, name: str) -> dict[str, Any]:
        project_id = uuid.uuid4().hex[:12]
        with _lock:
            self.project_dir(project_id).mkdir(parents=True, exist_ok=True)
            doc = {
                "id": project_id,
                "name": name,
                "created_at": _now(),
                "updated_at": _now(),
                "source": None,
                "calibration": {
                    "px_per_m": None,
                    "source": "uncalibrated",
                    "calibrated": False,
                },
                "settings": {
                    "wall_height_m": 3.0,
                    "wall_thickness_m": 0.15,
                    "min_room_area_m2": 1.5,
                },
                "walls": [],
                "rooms": [],
                "openings": [],
                "meta": {"warnings": [], "stats": {}, "processed": False},
            }
            self._write(project_id, doc)
            return doc

    def get(self, project_id: str) -> dict[str, Any]:
        path = self.doc_path(project_id)
        if not path.exists():
            raise KeyError(project_id)
        with _lock:
            return json.loads(path.read_text())

    def save(self, doc: dict[str, Any]) -> dict[str, Any]:
        doc["updated_at"] = _now()
        with _lock:
            self._write(doc["id"], doc)
        return doc

    def list(self) -> list[dict[str, Any]]:
        out = []
        for child in sorted(self.root.iterdir()):
            if child.is_dir() and (child / "project.json").exists():
                try:
                    doc = json.loads((child / "project.json").read_text())
                except json.JSONDecodeError:
                    continue
                out.append(
                    {
                        "id": doc["id"],
                        "name": doc["name"],
                        "created_at": doc.get("created_at"),
                        "updated_at": doc.get("updated_at"),
                        "processed": doc.get("meta", {}).get("processed", False),
                        "rooms": len(doc.get("rooms", [])),
                    }
                )
        return sorted(out, key=lambda d: d.get("updated_at") or "", reverse=True)

    def delete(self, project_id: str) -> None:
        with _lock:
            path = self.project_dir(project_id)
            if path.exists():
                shutil.rmtree(path)

    # ------------------------------------------------------------------ write
    def _write(self, project_id: str, doc: dict[str, Any]) -> None:
        path = self.doc_path(project_id)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2))
        tmp.replace(path)


store = ProjectStore()
