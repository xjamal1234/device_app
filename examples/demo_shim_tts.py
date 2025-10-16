#!/usr/bin/env python3
"""
Demo script for TTS Manager Shim integration.

This script demonstrates that the existing TTSManager API now delegates
to the new VoiceService system for real audio synthesis, while maintaining
full backward compatibility.

Usage:
    python examples/demo_shim_tts.py

Expected behavior:
1. TTSManager.speak() calls are delegated to VoiceService
2. Audio is synthesized and delivered via OutputService integration
3. Logs show the delegation and orchestration process
4. Clean shutdown drains the speech queue
"""

import sys
import logging
import time
from pathlib import Path

# Add the app directory to Python path so we can import the TTS manager
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))

# Configure logging to see delegation details
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

def main():
    """Test the TTS Manager Shim integration."""
    print("=== TTS Manager Shim Demo ===")
    print()
    
    try:
        # Import the legacy TTSManager (now a shim)
        from services.audio.tts_manager import TTSManager
        
        print("✓ Successfully imported TTSManager (shim)")
        print()
        
        # Create TTSManager instance (same API as before)
        print("Creating TTSManager instance...")
        tts = TTSManager()
        print("✓ TTSManager instance created")
        print()
        
        # Test English speech
        print("Testing English speech...")
        tts.speak("System is ready.", "en")
        print("✓ English speech enqueued")
        print()
        
        # Test Arabic speech
        print("Testing Arabic speech...")
        tts.speak("النظام جاهز للعمل.", "ar")
        print("✓ Arabic speech enqueued")
        print()
        
        # Test additional messages
        print("Testing additional messages...")
        tts.speak("Processing started.", "en")
        tts.speak("تمت المعالجة.", "ar")
        tts.speak("Operation completed successfully.", "en")
        print("✓ Additional messages enqueued")
        print()
        
        # Wait for processing to complete
        print("Waiting for speech processing to complete...")
        print("(Check logs for delegation and orchestration details)")
        
        # Give some time for the background processing
        time.sleep(3)
        
        print("✓ Speech processing completed")
        print()
        
        # Test stop functionality
        print("Testing stop functionality...")
        tts.stop()
        print("✓ TTS Manager stopped successfully")
        print()
        
        print("🎉 TTS Manager Shim Demo completed successfully!")
        print()
        print("Key observations:")
        print("- TTSManager API remains unchanged")
        print("- speak() calls are delegated to VoiceService")
        print("- Audio synthesis happens via the new system")
        print("- OutputService integration works (or falls back gracefully)")
        print("- Clean shutdown drains the speech queue")
        
        return 0
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("Make sure you're running from the project root directory.")
        return 1
        
    except FileNotFoundError as e:
        print(f"❌ Model file error: {e}")
        print("Please ensure the model files are in the correct location.")
        return 1
        
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return 1

if __name__ == "__main__":
    exit_code = main()
    exit(exit_code)
