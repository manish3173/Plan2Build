"""Robust scale estimation with multiple fallback methods."""

from __future__ import annotations

from typing import Optional
import cv2
import numpy as np

# Try to import text detector
try:
    from .text_detector import DimensionDetector
    TEXT_DETECTOR_AVAILABLE = True
except ImportError:
    TEXT_DETECTOR_AVAILABLE = False


def estimate_scale_robust(image: np.ndarray) -> float:
    """Robust scale estimation using multiple methods with weighted voting.
    
    Returns pixels-per-meter estimate.
    """
    h, w = image.shape
    
    estimates = []
    weights = []
    
    # Method 1: Text/dimension detection (highest priority)
    if TEXT_DETECTOR_AVAILABLE:
        try:
            detector = DimensionDetector(use_ocr=True)
            dimensions = detector.detect_dimensions(image)
            
            if dimensions:
                scale = detector.find_scale_from_dimensions(dimensions, (w, h))
                if scale and 30 <= scale <= 250:
                    estimates.append(scale)
                    weights.append(0.9)
        except Exception:
            pass
    
    # Method 2: Wall thickness analysis (high priority)
    try:
        thickness_scale = _estimate_from_wall_thickness(image)
        if thickness_scale:
            estimates.append(thickness_scale)
            weights.append(0.7)
    except Exception:
        pass
    
    # Method 3: Room size analysis (medium priority)
    try:
        room_scale = _estimate_from_room_sizes(image)
        if room_scale:
            estimates.append(room_scale)
            weights.append(0.5)
    except Exception:
        pass
    
    # Method 4: Image resolution heuristic (low priority)
    size_scale = _estimate_from_image_size(w, h)
    estimates.append(size_scale)
    weights.append(0.3)
    
    # Weighted average
    if estimates and weights:
        total_weight = sum(weights)
        weighted_avg = sum(e * w for e, w in zip(estimates, weights)) / total_weight
        
        # Round to common architectural scales
        common_scales = [30, 40, 50, 60, 75, 100, 125, 150, 200]
        closest = min(common_scales, key=lambda s: abs(s - weighted_avg))
        
        return float(closest)
    
    return 100.0  # Safe default


def _estimate_from_wall_thickness(image: np.ndarray) -> Optional[float]:
    """Estimate scale from wall thickness assuming 10-30cm walls."""
    _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    
    h, w = binary.shape
    
    # Create wall mask
    kernel_size = max(5, min(h, w) // 100)
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_size, 1))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, kernel_size))
    
    h_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)
    v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_kernel)
    walls = cv2.bitwise_or(h_lines, v_lines)
    
    if not walls.any():
        return None
    
    # Measure wall thickness with distance transform
    dist = cv2.distanceTransform(walls, cv2.DIST_L2, 3)
    thickness_samples = dist[dist > 0]
    
    if len(thickness_samples) == 0:
        return None
    
    # Wall thickness is roughly 2 * distance value
    median_thickness_px = 2 * np.median(thickness_samples)
    
    # Assume typical wall thickness: 15cm (0.15m)
    # Try range of assumptions and pick most plausible
    estimates = []
    for assumed_thickness_m in [0.10, 0.15, 0.20, 0.25]:
        scale = median_thickness_px / assumed_thickness_m
        if 30 <= scale <= 250:
            estimates.append(scale)
    
    if estimates:
        return float(np.median(estimates))
    
    return None


def _estimate_from_room_sizes(image: np.ndarray) -> Optional[float]:
    """Estimate scale from room contour sizes assuming 3-5m typical rooms."""
    _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    
    # Invert to find white space (rooms)
    free_space = 255 - binary
    
    # Clean up
    kernel = np.ones((3, 3), np.uint8)
    free_space = cv2.morphologyEx(free_space, cv2.MORPH_OPEN, kernel)
    
    # Find contours
    contours, _ = cv2.findContours(free_space, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if not contours:
        return None
    
    # Get bounding box sizes
    bbox_sizes = []
    total_area = image.size
    
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < total_area * 0.001:  # Too small
            continue
        if area > total_area * 0.5:  # Too large (probably exterior)
            continue
        
        x, y, w, h = cv2.boundingRect(contour)
        bbox_size = max(w, h)
        bbox_sizes.append(bbox_size)
    
    if not bbox_sizes:
        return None
    
    # Assume typical room dimension: 4m
    median_size_px = np.median(bbox_sizes)
    typical_room_m = 4.0
    
    scale = median_size_px / typical_room_m
    
    if 30 <= scale <= 250:
        return float(scale)
    
    return None


def _estimate_from_image_size(width: int, height: int) -> float:
    """Fallback: estimate from image dimensions."""
    max_dim = max(width, height)
    
    if max_dim > 3000:
        return 150.0
    elif max_dim > 2000:
        return 125.0
    elif max_dim > 1500:
        return 100.0
    elif max_dim > 1000:
        return 75.0
    elif max_dim > 600:
        return 60.0
    else:
        return 50.0


def auto_detect_scale(image: np.ndarray, user_hint: Optional[float] = None) -> float:
    """Main entry point with optional user hint override."""
    if user_hint is not None and user_hint > 0:
        return user_hint
    
    estimated = estimate_scale_robust(image)
    
    # Sanity bounds
    if estimated < 30:
        estimated = 50.0
    elif estimated > 250:
        estimated = 150.0
    
    return float(estimated)
