#!/usr/bin/env python3
"""
Demo script for voice feedback TTS system.

This script demonstrates the VoiceService functionality by:
1. Creating a VoiceService with model paths
2. Setting up a delivery callback that saves audio to temp files
3. Enqueueing various speech requests with different priorities
4. Waiting for completion and cleaning up

Usage:
    python examples/demo_voice_feedback.py

Note: This script requires the actual .onnx model files to be present in the models/ directory.
"""

import os
import tempfile
import logging
import time
from pathlib import Path

# Add the app directory to Python path so we can import the voice package
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

from services.audio.voice import VoiceService, MESSAGES

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

# Model paths - configurable at the top of the script
AR_MODEL_PATH = "models/ar_JO-kareem-low.onnx"
EN_MODEL_PATH = "models/en_US-amy-medium.onnx"

def file_delivery(audio_bytes: bytes, meta: dict):
    """
    Delivery callback that saves audio bytes to temporary files.
    
    This demonstrates how to handle the audio output without touching speakers.
    In a real application, this would be where you'd send the audio to speakers,
    save to files, or stream over network.
    
    Args:
        audio_bytes: WAV audio data
        meta: Metadata dictionary with request details
    """
    # Save to temp file to verify bytes without touching speakers
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="voice_demo_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(audio_bytes)
        
        print(f"[DELIVER] {len(audio_bytes)} bytes -> {path}")
        print(f"          Key: {meta.get('key', 'custom')}")
        print(f"          Lang: {meta.get('lang', 'unknown')}")
        print(f"          Priority: {meta.get('priority', 'unknown')}")
        print(f"          Text length: {meta.get('text_length', 'unknown')}")
        print(f"          Request ID: {meta.get('request_id', 'unknown')}")
        print()
        
    except Exception as e:
        print(f"[ERROR] Failed to save audio file: {e}")

def check_model_files():
    """Check if model files exist and provide helpful error messages."""
    missing_files = []
    
    for model_path in [AR_MODEL_PATH, EN_MODEL_PATH]:
        path = Path(model_path)
        if not path.exists():
            missing_files.append(str(path))
        
        # Also check for the .json sidecar file
        json_path = path.with_suffix('.onnx.json')
        if not json_path.exists():
            missing_files.append(str(json_path))
    
    if missing_files:
        print("ERROR: Missing model files:")
        for file_path in missing_files:
            print(f"  - {file_path}")
        print()
        print("Please ensure the following files are present:")
        print(f"  - {AR_MODEL_PATH}")
        print(f"  - {AR_MODEL_PATH}.json")
        print(f"  - {EN_MODEL_PATH}")
        print(f"  - {EN_MODEL_PATH}.json")
        print()
        print("You can copy them from app/services/audio/models/ to models/")
        return False
    
    return True

def main():
    """Main demo function."""
    print("=== Voice Feedback TTS Demo ===")
    print()
    
    # Check if model files exist
    if not check_model_files():
        return 1
    
    try:
        # Create voice service
        print("Initializing VoiceService...")
        voice = VoiceService(
            ar_model_path=AR_MODEL_PATH,
            en_model_path=EN_MODEL_PATH,
            delivery=file_delivery
        )
        print("VoiceService initialized successfully!")
        print()
        
        # Demonstrate various speech requests
        print("Enqueueing speech requests...")
        
        # High priority system message
        voice.say_key("system.ready", lang="en", priority=1)
        
        # Normal priority Arabic message
        voice.say_key("processing.start", priority=5)
        
        # Custom text with high priority
        voice.say_text("Custom high-priority message", priority=2)
        
        # Error message
        voice.say_key("error.network", priority=1)
        
        # Low priority info message
        voice.say_key("info.connected", priority=9)
        
        # Custom Arabic text
        voice.say_text("مرحبا بك في النظام", priority=5)
        
        print("All requests enqueued!")
        print()
        
        # Wait for processing to complete
        print("Processing speech requests...")
        while voice.is_busy():
            queue_size = voice.queue_size()
            print(f"Queue size: {queue_size}")
            time.sleep(0.5)
        
        print("All speech requests completed!")
        print()
        
        # Clean up
        print("Stopping VoiceService...")
        voice.stop()
        print("Demo completed successfully!")
        
        return 0
        
    except FileNotFoundError as e:
        print(f"ERROR: Model file not found: {e}")
        print("Please ensure the model files are in the correct location.")
        return 1
        
    except Exception as e:
        print(f"ERROR: {e}")
        return 1

if __name__ == "__main__":
    exit_code = main()
    exit(exit_code)


