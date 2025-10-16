"""
Standalone OCR module using EasyOCR for line-structured text extraction.

This module provides both CLI and importable API for running OCR on images
and extracting text lines in reading order (top-to-bottom, left-to-right).

Usage:
    CLI: python app/services/vision/ocr.py [image_path]
    API: from app.services.vision.ocr import run_ocr, save_json

The module outputs JSON in the format: {"lines": ["line 1", "line 2", "..."]}
"""

import os
import sys
import json
import numpy as np
import easyocr
import cv2
from typing import List

# Supported languages for OCR
LANGUAGES = ['en', 'ar']

def _abspath_here(*parts: str) -> str:
    """Get absolute path relative to this module's directory."""
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)

# Default paths
DEFAULT_IMAGE = _abspath_here("pic.jpg")
DEFAULT_OUTPUT = _abspath_here("ocr_lines.json")


def imread_unicode(path: str) -> np.ndarray:
    """
    Read image with Unicode-safe path handling.
    
    Args:
        path: Path to image file
        
    Returns:
        BGR image as numpy ndarray
        
    Raises:
        ValueError: If image cannot be read
    """
    data = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Failed to read image: {path}")
    return img


def _top_y(bbox) -> float:
    """Get minimum Y coordinate from bounding box."""
    return min(pt[1] for pt in bbox)


def _left_x(bbox) -> float:
    """Get minimum X coordinate from bounding box."""
    return min(pt[0] for pt in bbox)


def run_ocr(image_path: str) -> List[str]:
    """
    Run OCR on an image and return text lines in reading order.
    
    Args:
        image_path: Path to image file
        
    Returns:
        List of text lines, sorted top-to-bottom, left-to-right
        
    Raises:
        FileNotFoundError: If image file doesn't exist
        ValueError: If image cannot be read
        Exception: If OCR processing fails
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    # Read image with Unicode-safe loader
    img = imread_unicode(image_path)
    
    # Initialize EasyOCR reader
    reader = easyocr.Reader(LANGUAGES, gpu=False)
    
    # Run OCR with paragraph=False to get individual text blocks
    results = reader.readtext(img, detail=1, paragraph=False)
    
    if not results:
        return []

    # Sort results: first by top Y coordinate, then by left X coordinate
    # This gives us reading order (top-to-bottom, left-to-right)
    results.sort(key=lambda r: (_top_y(r[0]), _left_x(r[0])))

    # Extract and clean text lines
    lines: List[str] = []
    for bbox, line_text, conf in results:
        # Normalize whitespace and strip
        cleaned_text = " ".join(str(line_text).split()).strip()
        if cleaned_text:  # Only add non-empty lines
            lines.append(cleaned_text)
    
    return lines


def save_json(lines: List[str], out_path: str) -> None:
    """
    Save text lines to JSON file with the required schema.
    
    Args:
        lines: List of text lines
        out_path: Output JSON file path
    """
    # Ensure output directory exists
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    
    # Write JSON with the exact required schema
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"lines": lines}, f, ensure_ascii=False, indent=4)


def main():
    """
    CLI entry point for standalone OCR processing.
    
    Usage:
        python ocr.py [image_path]
        
    If no image_path is provided, uses DEFAULT_IMAGE.
    Output is written to DEFAULT_OUTPUT.
    """
    # Get image path from command line or use default
    image_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_IMAGE
    
    try:
        # Run OCR on the image
        lines = run_ocr(image_path)
        
        # Save results to JSON
        save_json(lines, DEFAULT_OUTPUT)
        
        # Print success summary
        print(f"✅ Line-structured OCR saved to: {DEFAULT_OUTPUT}")
        print(f"   Detected {len(lines)} line(s).")
        
        # Print lines for debugging (optional)
        if lines:
            print("   Lines detected:")
            for i, line in enumerate(lines, 1):
                print(f"   {i}: {line}")
        
    except FileNotFoundError as e:
        print(f"⚠️ Image file not found: {e}")
        print(f"   Expected location: {DEFAULT_IMAGE}")
        print(f"   You can also pass an image path as an argument:")
        print(f"   python {sys.argv[0]} /path/to/your/image.jpg")
        
        # Write empty JSON so downstream tools don't crash
        save_json([], DEFAULT_OUTPUT)
        print(f"   Created empty result file: {DEFAULT_OUTPUT}")
        sys.exit(1)
        
    except Exception as e:
        print(f"⚠️ OCR failed: {e}")
        
        # Write empty JSON so downstream tools don't crash
        save_json([], DEFAULT_OUTPUT)
        print(f"   Created empty result file: {DEFAULT_OUTPUT}")
        sys.exit(1)


if __name__ == "__main__":
    main()