from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProcessOptions(BaseModel):
    page: int = Field(0, ge=0)
    px_per_m: float | None = Field(None, gt=10, lt=100_000)
    wall_height_m: float = Field(3.0, ge=1.0, le=20.0)
    min_room_area_m2: float = Field(1.5, ge=0.5, le=200.0)
    detect_diagonals: bool = True
    bridge_openings: bool = True


class CalibrationRequest(BaseModel):
    """Either supply a direct scale or a measured reference dimension."""

    px_per_m: float | None = Field(None, gt=10, lt=100_000)
    p1: list[float] | None = None
    p2: list[float] | None = None
    length_m: float | None = Field(None, gt=0.05, lt=500)
    page: int | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    wall_height_m: float | None = Field(None, ge=1.0, le=20.0)
    wall_thickness_m: float | None = Field(None, ge=0.04, le=0.8)


class RoomUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    polygon: list[list[float]] | None = None
    source: Literal["auto", "manual"] | None = None


class RoomCreate(BaseModel):
    """A room drawn by hand, in page pixels."""

    polygon_px: list[list[float]] = Field(..., min_length=3)
    name: str | None = Field(None, max_length=80)


class OpeningUpdate(BaseModel):
    type: Literal["door", "window", "opening"] | None = None
    width_m: float | None = Field(None, gt=0.2, le=6.0)
    offset_m: float | None = Field(None, ge=0)
    source: Literal["auto", "manual"] | None = None


class WallUpdate(BaseModel):
    thickness_m: float | None = Field(None, ge=0.04, le=0.8)
    height_m: float | None = Field(None, ge=1.0, le=20.0)
    source: Literal["auto", "manual"] | None = None


class WallCreate(BaseModel):
    """Create a wall manually, in page pixels."""

    x1: float
    y1: float
    x2: float
    y2: float
    thickness_m: float | None = Field(None, gt=0, le=5)
    height_m: float | None = Field(None, gt=0, le=30)


class EraseRequest(BaseModel):
    """Remove selected walls by ID, then re-detect rooms."""
    wall_ids: list[str] = Field(..., min_length=1)
    page: int | None = Field(None, ge=0)
