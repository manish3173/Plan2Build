from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from ..services.export_service import IFC_AVAILABLE, build_ifc, ifc_status
from ..services.pipeline import geometry_payload
from ..services.storage import store

router = APIRouter(prefix="/api/export", tags=["export"])


@router.get("/status")
def export_status() -> dict:
    return {"ifc": ifc_status(), "glb": True, "obj": True, "json": True}


@router.get("/ifc/{project_id}")
def export_ifc(project_id: str) -> Response:
    if not IFC_AVAILABLE:
        raise HTTPException(status_code=409, detail=ifc_status()["reason"])
    try:
        project = store.get(project_id)
    except (KeyError, ValueError):
        raise HTTPException(status_code=404, detail="project not found")
    payload = geometry_payload(project)
    if not payload["walls"]:
        raise HTTPException(status_code=409,
                            detail="nothing to export: no walls detected")
    try:
        data = build_ifc(payload)
    except Exception as exc:  # pragma: no cover - exporter edge cases
        raise HTTPException(status_code=500, detail=f"IFC generation failed: {exc}")
    filename = f"{project['id']}-model.ifc"
    return Response(
        content=data,
        media_type="application/ifc",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
