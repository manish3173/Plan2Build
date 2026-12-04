from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from ..config import MAX_IMAGE_PIXELS, MIN_IMAGE_EDGE


def decode_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("file is not a readable image")
    h, w = image.shape[:2]
    if h * w > MAX_IMAGE_PIXELS:
        raise ValueError(f"image is too large ({w}x{h}); max {MAX_IMAGE_PIXELS} pixels")
    if min(h, w) < MIN_IMAGE_EDGE:
        raise ValueError(f"image is too small ({w}x{h}); min edge {MIN_IMAGE_EDGE}px")
    return image


def flatten_on_white(image: np.ndarray) -> np.ndarray:
    """Composite alpha over white so transparent PNG exports still read as ink."""
    if image.ndim == 3 and image.shape[2] == 4:
        alpha = image[:, :, 3:4].astype(np.float32) / 255.0
        rgb = image[:, :, :3].astype(np.float32)
        out = rgb * alpha + 255.0 * (1.0 - alpha)
        return out.astype(np.uint8)
    return image


def save_page(image: np.ndarray, out_path: Path) -> tuple[int, int]:
    image = flatten_on_white(image)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(out_path), image)
    if not ok:
        raise ValueError("could not write page image")
    h, w = image.shape[:2]
    return w, h
