from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = Path(os.environ.get("PLAN2BUILD_DATA", BASE_DIR / "data"))
PROJECTS_DIR = DATA_DIR / "projects"
SAMPLES_DIR = PROJECT_ROOT / "samples"

MAX_UPLOAD_BYTES = 40 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MIN_IMAGE_EDGE = 160
MAX_PDF_PAGES = 12

# Rendering resolution for PDF pages: longest edge in pixels.
PDF_TARGET_LONG_EDGE = 2400

ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
ALLOWED_PDF_EXT = {".pdf"}

DEFAULT_WALL_HEIGHT_M = 3.0
DEFAULT_WALL_THICKNESS_M = 0.15
DEFAULT_PX_PER_M = 100.0
MIN_ROOM_AREA_M2 = 1.5

# Openings
DOOR_HEIGHT_M = 2.1
WINDOW_SILL_M = 0.9
WINDOW_HEIGHT_M = 1.5


def ensure_dirs() -> None:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
