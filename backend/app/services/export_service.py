"""Export services.

GLB/OBJ are produced in the browser from the exact scene geometry. JSON is
served by the API. IFC is produced here with IfcOpenShell when installed; if
it is not, the endpoint reports that clearly rather than emitting a fake file.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Any

try:  # pragma: no cover - exercised only when the optional dependency exists
    import ifcopenshell
    import ifcopenshell.api
    import numpy as np

    IFC_AVAILABLE = True
    IFC_VERSION = getattr(ifcopenshell, "version", "unknown")
except Exception:  # pragma: no cover
    IFC_AVAILABLE = False
    IFC_VERSION = None


def ifc_status() -> dict[str, Any]:
    return {
        "available": IFC_AVAILABLE,
        "version": IFC_VERSION,
        "reason": None if IFC_AVAILABLE else (
            "IfcOpenShell is not installed. Install it with "
            "`pip install ifcopenshell` to enable IFC export."
        ),
    }


def wall_solids(wall: dict[str, Any]) -> list[dict[str, float]]:
    """Split a wall into solid boxes around its openings.

    Each solid is (offset, length, z0, z1) along the wall, in metres.
    """
    length = wall["length_m"]
    height = wall["height_m"]
    solids: list[dict[str, float]] = []
    cursor = 0.0
    for op in sorted(wall.get("openings", []), key=lambda o: o["offset_m"]):
        start = max(0.0, min(op["offset_m"], length))
        end = max(start, min(op["offset_m"] + op["width_m"], length))
        if start > cursor + 0.005:
            solids.append({"offset": cursor, "length": start - cursor,
                           "z0": 0.0, "z1": height})
        top = op.get("sill_m", 0.0) + op.get("height_m", height)
        if op["type"] == "window" and op.get("sill_m", 0) > 0.01:
            solids.append({"offset": start, "length": end - start,
                           "z0": 0.0, "z1": op["sill_m"]})
        if height > top + 0.01:
            solids.append({"offset": start, "length": end - start,
                           "z0": top, "z1": height})
        cursor = max(cursor, end)
    if length > cursor + 0.005:
        solids.append({"offset": cursor, "length": length - cursor,
                       "z0": 0.0, "z1": height})
    return [s for s in solids if s["length"] > 0.01 and s["z1"] - s["z0"] > 0.01]


def _placement(x: float, y: float, z: float, theta: float):
    c, s = math.cos(theta), math.sin(theta)
    return np.array([
        [c, -s, 0.0, x],
        [s, c, 0.0, y],
        [0.0, 0.0, 1.0, z],
        [0.0, 0.0, 0.0, 1.0],
    ])


def build_ifc(payload: dict[str, Any]) -> bytes:
    if not IFC_AVAILABLE:  # pragma: no cover
        raise RuntimeError("IfcOpenShell is not available")

    run = ifcopenshell.api.run
    model = ifcopenshell.file(schema="IFC4")
    project = run("root.create_entity", model, ifc_class="IfcProject",
                  name=payload.get("name", "Plan2Build model"))
    run("unit.assign_unit", model, length={"is_metric": True, "raw": "METERS"})
    context = run("context.add_context", model, context_type="Model")
    body = run("context.add_context", model, context_type="Model",
               context_identifier="Body", target_view="MODEL_VIEW", parent=context)

    site = run("root.create_entity", model, ifc_class="IfcSite", name="Site")
    building = run("root.create_entity", model, ifc_class="IfcBuilding",
                   name=payload.get("name", "Building"))
    storey = run("root.create_entity", model, ifc_class="IfcBuildingStorey",
                 name="Level 0")
    run("aggregate.assign_object", model, products=[site], relating_object=project)
    run("aggregate.assign_object", model, products=[building], relating_object=site)
    run("aggregate.assign_object", model, products=[storey], relating_object=building)
    for element in (site, building, storey):
        run("geometry.edit_object_placement", model, product=element, matrix=np.eye(4))

    for wall in payload.get("walls", []):
        (x1, y1), (x2, y2) = wall["start"], wall["end"]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.05:
            continue
        theta = math.atan2(dy, dx)
        ux, uy = dx / length, dy / length
        for index, solid in enumerate(wall_solids(wall), start=1):
            element = run("root.create_entity", model, ifc_class="IfcWall",
                          name=f"{wall['id']} span {index}")
            rep = run("geometry.add_wall_representation", model, context=body,
                      length=solid["length"], height=solid["z1"] - solid["z0"],
                      thickness=wall["thickness_m"])
            run("geometry.assign_representation", model, product=element,
                representation=rep)
            run("spatial.assign_container", model, products=[element],
                relating_structure=storey)
            px = x1 + ux * solid["offset"]
            py = y1 + uy * solid["offset"]
            run("geometry.edit_object_placement", model, product=element,
                matrix=_placement(px, py, solid["z0"], theta))

    for index, slab in enumerate(payload.get("slabs", []), start=1):
        if len(slab) < 3:
            continue
        element = run("root.create_entity", model, ifc_class="IfcSlab",
                      name=f"Floor slab {index}")
        rep = run("geometry.add_slab_representation", model, context=body,
                  depth=0.12, offset=-0.12,
                  polyline=[(float(x), float(y)) for x, y in slab])
        run("geometry.assign_representation", model, product=element,
            representation=rep)
        run("spatial.assign_container", model, products=[element],
            relating_structure=storey)
        run("geometry.edit_object_placement", model, product=element, matrix=np.eye(4))

    with tempfile.NamedTemporaryFile(suffix=".ifc", delete=False) as handle:
        path = Path(handle.name)
    try:
        model.write(str(path))
        return path.read_bytes()
    finally:
        path.unlink(missing_ok=True)
