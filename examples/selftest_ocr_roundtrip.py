#!/usr/bin/env python3
"""
Self-test: OCR round-trip test for complete OCR → TTS → OutputService flow.

This test verifies that OCR results can be processed through the complete
TTS pipeline with proper JSON schema validation.
"""

import sys
import time
import threading
import json
import logging
from pathlib import Path

# Add app directory to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.bus import EventBus
from app.services.audio.voice_singleton import get_voice
from app.services.audio.reading_session import ReadingSession
from app.services.vision.ocr import run_ocr, DEFAULT_IMAGE
from app.core import events


class MockOutputService:
    """Mock OutputService for OCR round-trip test."""
    
    def __init__(self, bus=None):
        self.bus = bus
        self.logger = logging.getLogger("MockOutputService")
        
    def play_wav_bytes(self, audio_bytes: bytes, request_id: str | None = None) -> None:
        """Mock WAV playback."""
        self.logger.info(f"[OutputService] Mock playing WAV bytes (size: {len(audio_bytes)}, request_id: {request_id})")
        
        def emit_done():
            time.sleep(0.05)  # Simulate playback
            if self.bus and request_id:
                self.bus.emit(events.AUDIO_DONE, {"request_id": request_id})
        
        thread = threading.Thread(target=emit_done, daemon=True)
        thread.start()


class TestResults:
    """Track test results and provide reporting."""
    
    def __init__(self):
        self.tests = []
        self.passed = 0
        self.failed = 0
    
    def add_test(self, name: str, passed: bool, details: str = ""):
        """Add a test result."""
        self.tests.append({"name": name, "passed": passed, "details": details})
        if passed:
            self.passed += 1
        else:
            self.failed += 1
    
    def print_summary(self):
        """Print test summary."""
        print("\n" + "="*60)
        print("OCR ROUND-TRIP TEST SUMMARY")
        print("="*60)
        
        for test in self.tests:
            status = "✅ PASS" if test["passed"] else "❌ FAIL"
            print(f"{status} {test['name']}")
            if test["details"]:
                print(f"    {test['details']}")
        
        print(f"\nTotal: {len(self.tests)} tests, {self.passed} passed, {self.failed} failed")
        
        if self.failed == 0:
            print("🎉 ALL TESTS PASSED!")
            return True
        else:
            print("💥 SOME TESTS FAILED!")
            return False


def test_ocr_schema(results: TestResults):
    """Test OCR JSON schema validation."""
    print("\n--- Testing OCR JSON Schema ---")
    
    try:
        # Try to run OCR
        lines = run_ocr(DEFAULT_IMAGE)
        
        results.add_test(
            "OCR execution",
            True,
            f"OCR returned {len(lines)} lines"
        )
        
        # Validate schema
        is_list = isinstance(lines, list)
        results.add_test(
            "OCR returns list",
            is_list,
            f"Type: {type(lines)}"
        )
        
        if is_list:
            all_strings = all(isinstance(line, str) for line in lines)
            results.add_test(
                "All lines are strings",
                all_strings,
                f"Sample types: {[type(line) for line in lines[:3]]}"
            )
            
            non_empty = [line for line in lines if line.strip()]
            results.add_test(
                "Non-empty lines exist",
                len(non_empty) > 0,
                f"Found {len(non_empty)} non-empty lines out of {len(lines)}"
            )
            
            return lines
        
    except Exception as e:
        results.add_test(
            "OCR execution",
            False,
            f"OCR failed: {e}"
        )
        
        # Use fallback data for schema testing
        fallback_lines = ["Test line 1", "Test line 2"]
        print(f"[OCR] Using fallback data: {fallback_lines}")
        return fallback_lines
    
    return []


def test_reading_session_with_ocr(results: TestResults, ocr_lines):
    """Test ReadingSession with OCR results."""
    print("\n--- Testing ReadingSession with OCR Results ---")
    
    # Setup
    bus = EventBus()
    
    # Create mock delivery callback
    def mock_delivery(audio_bytes, meta):
        logger = logging.getLogger("MockDelivery")
        request_id = meta.get("request_id")
        logger.info(f"[Voice] Delivering audio bytes (size: {len(audio_bytes)}, request_id: {request_id})")
        
        mock_output = MockOutputService(bus)
        mock_output.play_wav_bytes(audio_bytes, request_id)
    
    # Get voice service with mock delivery
    try:
        voice = get_voice(delivery=mock_delivery, bus=bus)
        results.add_test(
            "Voice service creation",
            True,
            "Voice service created successfully"
        )
    except Exception as e:
        results.add_test(
            "Voice service creation",
            False,
            f"Failed to create voice service: {e}"
        )
        return
    
    # Create reading session
    session = ReadingSession(bus=bus, voice=voice, mode="auto")
    
    # Track events
    events_received = []
    audio_done_events = []
    
    def track_reading_event(event_type, data):
        events_received.append({"type": event_type, "data": data})
        print(f"[Bus] Received {event_type}: {data}")
    
    def track_audio_done(data):
        audio_done_events.append(data)
        print(f"[Bus] Received AUDIO_DONE: {data}")
    
    # Subscribe to events
    bus.subscribe(events.READING_START, lambda data: track_reading_event(events.READING_START, data))
    bus.subscribe(events.READING_LINE_START, lambda data: track_reading_event(events.READING_LINE_START, data))
    bus.subscribe(events.READING_LINE_END, lambda data: track_reading_event(events.READING_LINE_END, data))
    bus.subscribe(events.READING_DONE, lambda data: track_reading_event(events.READING_DONE, data))
    bus.subscribe(events.AUDIO_DONE, track_audio_done)
    
    # Start reading
    print(f"[ReadingSession] Starting with {len(ocr_lines)} OCR lines")
    session.start(ocr_lines, mode="auto")
    
    # Wait for completion
    timeout = 10.0
    start_time = time.time()
    
    while not session.is_done() and (time.time() - start_time) < timeout:
        time.sleep(0.1)
    
    results.add_test(
        "ReadingSession completion",
        session.is_done(),
        f"Session state: {session.state}"
    )
    
    results.add_test(
        "All lines processed",
        session.index == len(ocr_lines),
        f"Processed {session.index}/{len(ocr_lines)} lines"
    )
    
    results.add_test(
        "AUDIO_DONE events received",
        len(audio_done_events) == len(ocr_lines),
        f"Expected {len(ocr_lines)}, got {len(audio_done_events)}"
    )
    
    # Verify event sequence
    event_types = [e["type"] for e in events_received]
    
    results.add_test(
        "READING_START event",
        events.READING_START in event_types,
        f"Event types: {event_types}"
    )
    
    results.add_test(
        "READING_DONE event",
        events.READING_DONE in event_types,
        f"Event types: {event_types}"
    )
    
    # Verify request ID integrity
    if len(audio_done_events) > 0:
        request_ids = [e.get("request_id") for e in audio_done_events]
        unique_ids = set(request_ids)
        
        results.add_test(
            "Request ID integrity",
            len(unique_ids) == len(request_ids) and all(id is not None for id in request_ids),
            f"IDs: {request_ids}"
        )


def main():
    """Run OCR round-trip tests."""
    print("📄 Running OCR Round-Trip Tests")
    print("=" * 60)
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    results = TestResults()
    
    # Test OCR schema
    ocr_lines = test_ocr_schema(results)
    
    # Test ReadingSession with OCR results
    if ocr_lines:
        test_reading_session_with_ocr(results, ocr_lines)
    
    # Print summary and exit
    success = results.print_summary()
    
    if not success:
        print("\n💡 Troubleshooting Tips:")
        print("- Check if OCR dependencies are installed: pip install easyocr opencv-python-headless")
        print("- Check if image file exists: ls app/services/vision/pic.jpg")
        print("- Check if model files are in models/ directory")
    
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
