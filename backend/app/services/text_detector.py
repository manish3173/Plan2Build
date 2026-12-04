"""Robust text and dimension detection for floor plans.

Extracts dimensions, room labels, and scale information from architectural drawings.
Works without external OCR dependencies using template matching and pattern recognition.
"""

from __future__ import annotations

import re
import math
from typing import Any, Optional, Tuple, List
import cv2
import numpy as np

try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False


class DimensionDetector:
    """Detect and parse dimension annotations in floor plans."""
    
    # Common dimension patterns
    DIMENSION_PATTERNS = [
        r'(\d+\.?\d*)\s*["\']?\s*[xX×]\s*(\d+\.?\d*)\s*["\']?',  # 10'x8'0" or 10x8
        r'(\d+)\'(\d+)"',  # 10'6"
        r'(\d+\.?\d*)\s*[mM]',  # 3.5m
        r'(\d+\.?\d*)\s*[fF][tT]',  # 10ft
        r'(\d+\.?\d*)\s*mm',  # 3500mm
        r'(\d+\.?\d*)\s*cm',  # 350cm
        r'(\d+\.?\d*)\s*m²',  # 25m² (area)
        r'(\d+\.?\d*)\s*sq\s*m',  # 25 sq m
    ]
    
    # Scale indicators
    SCALE_PATTERNS = [
        r'1:(\d+)',  # 1:100
        r'1/(\d+)',  # 1/100
        r'scale\s*[:\-]?\s*1\s*[:\-/]\s*(\d+)',  # scale: 1:100
    ]
    
    def __init__(self, use_ocr: bool = True):
        """Initialize detector.
        
        Args:
            use_ocr: Whether to use Tesseract OCR (if available)
        """
        self.use_ocr = use_ocr and TESSERACT_AVAILABLE
    
    def detect_dimensions(self, image: np.ndarray) -> List[dict[str, Any]]:
        """Detect dimension annotations in the image.
        
        Returns list of detected dimensions with locations and values.
        """
        dimensions = []
        
        # Method 1: Template-based detection (dimension lines with arrows)
        dim_lines = self._detect_dimension_lines(image)
        dimensions.extend(dim_lines)
        
        # Method 2: OCR-based text detection
        if self.use_ocr:
            ocr_dims = self._detect_ocr_dimensions(image)
            dimensions.extend(ocr_dims)
        else:
            # Fallback: pattern matching on preprocessed text regions
            text_dims = self._detect_text_regions(image)
            dimensions.extend(text_dims)
        
        return dimensions
    
    def _detect_dimension_lines(self, image: np.ndarray) -> List[dict[str, Any]]:
        """Detect dimension lines with arrows/ticks."""
        dimensions = []
        
        # Preprocess for line detection
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # Detect thin horizontal/vertical lines (dimension lines)
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        # Find horizontal dimension lines
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (40, 1))
        h_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)
        
        # Find vertical dimension lines
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 40))
        v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_kernel)
        
        # Combine
        dim_lines = cv2.bitwise_or(h_lines, v_lines)
        
        # Find contours of dimension lines
        contours, _ = cv2.findContours(dim_lines, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 50:  # Too small
                continue
            
            x, y, w, h = cv2.boundingRect(contour)
            
            # Check if it's a dimension line (high aspect ratio)
            aspect = max(w, h) / (min(w, h) + 1)
            if aspect < 10:  # Not elongated enough
                continue
            
            dimensions.append({
                'type': 'dimension_line',
                'bbox': (x, y, w, h),
                'orientation': 'horizontal' if w > h else 'vertical',
                'length_px': max(w, h),
                'confidence': 0.6,
            })
        
        return dimensions
    
    def _detect_ocr_dimensions(self, image: np.ndarray) -> List[dict[str, Any]]:
        """Use OCR to detect dimension text."""
        if not TESSERACT_AVAILABLE:
            return []
        
        dimensions = []
        
        try:
            # Preprocess for OCR
            if len(image.shape) == 3:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            else:
                gray = image.copy()
            
            # Enhance contrast for text
            gray = cv2.medianBlur(gray, 3)
            enhanced = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, 31, 10
            )
            
            # Run OCR with detailed data
            data = pytesseract.image_to_data(
                enhanced, 
                output_type=pytesseract.Output.DICT,
                config='--psm 11'  # Sparse text mode
            )
            
            n_boxes = len(data['text'])
            for i in range(n_boxes):
                text = data['text'][i].strip()
                conf = int(data['conf'][i])
                
                if not text or conf < 30:
                    continue
                
                # Try to match dimension patterns
                parsed = self._parse_dimension_text(text)
                if parsed:
                    x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
                    dimensions.append({
                        'type': 'dimension_text',
                        'bbox': (x, y, w, h),
                        'text': text,
                        'parsed': parsed,
                        'confidence': conf / 100.0,
                    })
        
        except Exception as e:
            # OCR failed, return what we have
            pass
        
        return dimensions
    
    def _detect_text_regions(self, image: np.ndarray) -> List[dict[str, Any]]:
        """Detect text regions without OCR using MSER or contours."""
        dimensions = []
        
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # Use MSER to find text-like regions
        try:
            mser = cv2.MSER_create(
                _delta=5,
                _min_area=20,
                _max_area=1000,
                _max_variation=0.5,
            )
            regions, _ = mser.detectRegions(gray)
            
            for region in regions:
                x, y, w, h = cv2.boundingRect(region)
                
                # Text-like aspect ratio
                aspect = w / (h + 1)
                if 0.3 < aspect < 10:  # Reasonable text aspect
                    dimensions.append({
                        'type': 'text_region',
                        'bbox': (x, y, w, h),
                        'confidence': 0.4,
                    })
        except Exception:
            pass
        
        return dimensions
    
    def _parse_dimension_text(self, text: str) -> Optional[dict[str, Any]]:
        """Parse dimension text into structured data."""
        result = {}
        
        # Try each pattern
        for pattern in self.DIMENSION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                groups = match.groups()
                
                # Parse based on pattern type
                if 'x' in pattern or 'X' in pattern or '×' in pattern:
                    # Room dimensions: width x length
                    result['type'] = 'room_size'
                    result['width'] = float(groups[0])
                    result['length'] = float(groups[1])
                    result['unit'] = self._detect_unit(text)
                
                elif '\'' in pattern and '"' in pattern:
                    # Feet and inches
                    result['type'] = 'dimension'
                    feet = float(groups[0])
                    inches = float(groups[1]) if len(groups) > 1 else 0
                    result['value_m'] = (feet * 0.3048) + (inches * 0.0254)
                    result['unit'] = 'imperial'
                
                elif 'm' in pattern.lower():
                    # Metric
                    result['type'] = 'dimension'
                    result['value_m'] = float(groups[0])
                    if 'mm' in text.lower():
                        result['value_m'] /= 1000
                    elif 'cm' in text.lower():
                        result['value_m'] /= 100
                    result['unit'] = 'metric'
                
                elif 'm²' in text or 'sq' in text.lower():
                    # Area
                    result['type'] = 'area'
                    result['area_m2'] = float(groups[0])
                    result['unit'] = 'metric'
                
                return result
        
        # Try scale patterns
        for pattern in self.SCALE_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return {
                    'type': 'scale',
                    'ratio': int(match.group(1)),
                    'unit': 'ratio'
                }
        
        return None
    
    def _detect_unit(self, text: str) -> str:
        """Detect measurement unit from text."""
        text_lower = text.lower()
        if 'm' in text_lower or 'cm' in text_lower or 'mm' in text_lower:
            return 'metric'
        elif '\'' in text or '"' in text or 'ft' in text_lower:
            return 'imperial'
        return 'unknown'
    
    def find_scale_from_dimensions(
        self,
        dimensions: List[dict[str, Any]],
        image_size: Tuple[int, int]
    ) -> Optional[float]:
        """Estimate pixels-per-meter from detected dimensions.
        
        Args:
            dimensions: List of detected dimensions
            image_size: (width, height) of image in pixels
        
        Returns:
            Estimated pixels per meter, or None if can't determine
        """
        estimates = []
        
        for dim in dimensions:
            if dim['type'] != 'dimension_text':
                continue
            
            parsed = dim.get('parsed', {})
            if parsed.get('type') == 'scale' and parsed.get('ratio'):
                # Direct scale annotation (e.g., "1:100")
                ratio = parsed['ratio']
                # At 1:100 scale, 1cm drawing = 100cm real = 1m
                # So 1cm in drawing = 1m real
                # Need to know drawing resolution...
                # Assume standard print: 300 DPI → ~11.8 px/mm
                px_per_cm = 11.8  # Standard print resolution
                ppm = px_per_cm * 100 / ratio  # px per meter
                estimates.append(ppm)
            
            elif parsed.get('type') == 'dimension' and parsed.get('value_m'):
                # Dimension with length
                bbox = dim['bbox']
                length_px = max(bbox[2], bbox[3])  # Assuming dimension is near the measured object
                value_m = parsed['value_m']
                
                # This is tricky - dimension text position may not match measured object
                # Skip for now
                pass
        
        if estimates:
            return float(np.median(estimates))
        
        return None


def detect_room_labels(image: np.ndarray) -> List[dict[str, Any]]:
    """Detect room name labels (BEDROOM, KITCHEN, etc.)."""
    labels = []
    
    if not TESSERACT_AVAILABLE:
        return labels
    
    try:
        # Preprocess
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # Run OCR
        data = pytesseract.image_to_data(
            gray,
            output_type=pytesseract.Output.DICT,
            config='--psm 11'
        )
        
        # Common room names
        room_keywords = [
            'bedroom', 'bed room', 'master', 'mbr',
            'kitchen', 'dining', 'living', 'hall',
            'bathroom', 'bath', 'toilet', 'wc', 'washroom',
            'balcony', 'terrace', 'porch', 'veranda',
            'study', 'office', 'den',
            'garage', 'store', 'storage', 'utility',
            'entry', 'foyer', 'lobby',
        ]
        
        n_boxes = len(data['text'])
        for i in range(n_boxes):
            text = data['text'][i].strip().lower()
            conf = int(data['conf'][i])
            
            if conf < 40:
                continue
            
            # Check if it's a room label
            for keyword in room_keywords:
                if keyword in text:
                    x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
                    labels.append({
                        'text': data['text'][i].strip(),
                        'bbox': (x, y, w, h),
                        'room_type': keyword,
                        'confidence': conf / 100.0,
                    })
                    break
    
    except Exception:
        pass
    
    return labels


def enhance_text_detection(image: np.ndarray) -> np.ndarray:
    """Enhance image for better text/dimension detection."""
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()
    
    # CLAHE for contrast enhancement
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    
    # Sharpen for better OCR
    kernel = np.array([[-1,-1,-1],
                       [-1, 9,-1],
                       [-1,-1,-1]])
    sharpened = cv2.filter2D(enhanced, -1, kernel)
    
    return sharpened
