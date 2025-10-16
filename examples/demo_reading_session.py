#!/usr/bin/env python3
"""
Demo script for ReadingSession with TTS integration.

This script demonstrates the complete pipeline:
OCR → ReadingSession → VoiceService → OutputService → ALSA

Usage:
    python examples/demo_reading_session.py [image_path]
    
If no image_path is provided, uses the default OCR image.
"""

import sys
import time
import logging
from pathlib import Path

# Add app directory to Python path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.bus import EventBus
from app.services.audio.voice_singleton import get_voice
from app.services.audio.reading_session import ReadingSession, load_lines_from_json
from app.services.vision.ocr import run_ocr, save_json, DEFAULT_IMAGE, DEFAULT_OUTPUT

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ReadingSessionDemo")


def main():
    """Main demo function."""
    # Get image path from command line or use default
    image_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_IMAGE
    
    logger.info(f"Starting ReadingSession demo with image: {image_path}")
    
    # Create event bus
    bus = EventBus()
    
    # Initialize voice service with bus for AUDIO_DONE events
    logger.info("Initializing voice service...")
    try:
        voice = get_voice(bus=bus)
        logger.info("Voice service initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize voice service: {e}")
        logger.info("Make sure model files are available in models/ directory")
        return 1
    
    # Try to get lines from OCR
    lines = []
    try:
        logger.info(f"Running OCR on: {image_path}")
        lines = run_ocr(image_path)
        logger.info(f"OCR detected {len(lines)} lines")
        
        # Save OCR results for inspection
        save_json(lines, DEFAULT_OUTPUT)
        logger.info(f"OCR results saved to: {DEFAULT_OUTPUT}")
        
    except Exception as e:
        logger.warning(f"OCR failed: {e}")
        logger.info("Using fallback demo lines...")
        
        # Fallback to hardcoded demo lines
        lines = [
            "Hello from the ReadingSession demo.",
            "This is line two of the demonstration.",
            "سطر عربي للتجربة.",
            "This system supports both English and Arabic text.",
            "The reading session can work in auto or single mode.",
            "Thank you for testing the TTS integration!"
        ]
        logger.info(f"Using {len(lines)} fallback demo lines")
    
    # Create reading session
    logger.info("Creating reading session...")
    session = ReadingSession(bus=bus, voice=voice, mode="auto")
    
    # Start reading
    logger.info("Starting reading session...")
    session.start(lines, mode="auto")
    
    # Keep process alive until reading is done
    logger.info("Reading in progress... Press Ctrl+C to interrupt")
    try:
        while not session.is_done():
            time.sleep(0.1)
        
        logger.info("Reading session completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("Demo interrupted by user")
        session.stop()
    
    logger.info("Demo finished")
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
