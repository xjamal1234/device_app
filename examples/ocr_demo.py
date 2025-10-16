#!/usr/bin/env python3
"""
Demo script for the standalone OCR module.

This script demonstrates how to use the OCR module programmatically,
importing the functions and running OCR on an image.

Usage:
    python examples/ocr_demo.py [image_path]
    
If no image_path is provided, uses the default image location.
"""

import sys
from pathlib import Path

# Add app directory to Python path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from services.vision.ocr import run_ocr, save_json, DEFAULT_IMAGE, DEFAULT_OUTPUT


def main():
    """Run OCR demo with optional image path."""
    # Get image path from command line or use default
    image_path = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "pic.jpg")
    
    print("=== OCR Demo ===")
    print(f"Processing image: {image_path}")
    print()
    
    try:
        # Run OCR on the image
        print("Running OCR...")
        lines = run_ocr(image_path)
        
        # Save results to JSON
        save_json(lines, DEFAULT_OUTPUT)
        
        # Print summary
        print(f"✅ OCR completed successfully!")
        print(f"   Detected {len(lines)} line(s)")
        print(f"   Results saved to: {DEFAULT_OUTPUT}")
        print()
        
        # Show detected lines
        if lines:
            print("Detected lines:")
            for i, line in enumerate(lines, 1):
                print(f"  {i}: {line}")
        else:
            print("No text lines detected in the image.")
        
        return 0
        
    except FileNotFoundError as e:
        print(f"❌ Image file not found: {e}")
        print(f"   Expected location: {DEFAULT_IMAGE}")
        print(f"   You can provide an image path as an argument:")
        print(f"   python examples/ocr_demo.py /path/to/your/image.jpg")
        return 1
        
    except Exception as e:
        print(f"❌ OCR processing failed: {e}")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
