#!/usr/bin/env python3
"""
Self-test: Smoke test for OCR → TTS → OutputService flow (no hardware).

This test mocks the OutputService to avoid ALSA dependencies while verifying
the complete event flow and request ID integrity.
"""

import sys
import time
import threading
import logging
from pathlib import Path

# Add app directory to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.bus import EventBus
from app.services.audio.voice_singleton import get_voice
from app.services.audio.reading_session import ReadingSession
from app.core import events


class MockOutputService:
    """Mock OutputService that simulates audio playback without ALSA."""
    
    def __init__(self, bus=None):
        self.bus = bus
        self.logger = logging.getLogger("MockOutputService")
        
    def play_wav_bytes(self, audio_bytes: bytes, request_id: str | None = None) -> None:
        """Mock WAV playback that emits AUDIO_DONE after a short delay."""
        self.logger.info(f"[OutputService] Mock playing WAV bytes (size: {len(audio_bytes)}, request_id: {request_id})")
        
        def emit_done():
            time.sleep(0.05)  # Simulate 50ms playback
            if self.bus and request_id:
                self.bus.emit(events.AUDIO_DONE, {"request_id": request_id})
                self.logger.info(f"[OutputService] Emitted AUDIO_DONE with request_id: {request_id}")
        
        # Run in background thread to simulate async playback
        thread = threading.Thread(target=emit_done, daemon=True)
        thread.start()
    
    def play_bytes(self, audio_bytes: bytes, sample_rate: int | None = None, request_id: str | None = None) -> None:
        """Mock bytes playback."""
        self.play_wav_bytes(audio_bytes, request_id)
    
    def play_file(self, path: str, request_id: str | None = None) -> None:
        """Mock file playback."""
        self.logger.info(f"[OutputService] Mock playing file: {path} (request_id: {request_id})")
        self.play_wav_bytes(b"mock_audio_data", request_id)


def create_mock_voice_service(bus):
    """Create a voice service with mocked OutputService."""
    
    def mock_delivery(audio_bytes, meta):
        """Mock delivery callback that uses MockOutputService."""
        logger = logging.getLogger("MockDelivery")
        request_id = meta.get("request_id")
        logger.info(f"[Voice] Delivering audio bytes (size: {len(audio_bytes)}, request_id: {request_id})")
        
        # Use mock output service
        mock_output = MockOutputService(bus)
        mock_output.play_wav_bytes(audio_bytes, request_id)
    
    # Get voice service with mock delivery
    voice = get_voice(delivery=mock_delivery, bus=bus)
    return voice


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
        print("SMOKE TEST SUMMARY")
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


def test_auto_mode(results: TestResults):
    """Test ReadingSession in auto mode."""
    print("\n--- Testing AUTO MODE ---")
    
    # Setup
    bus = EventBus()
    voice = create_mock_voice_service(bus)
    session = ReadingSession(bus=bus, voice=voice, mode="auto")
    
    # Track events
    events_received = []
    
    def track_event(event_type, data):
        events_received.append({"type": event_type, "data": data})
        print(f"[Bus] Received {event_type}: {data}")
    
    # Subscribe to all reading events
    for event in [events.READING_START, events.READING_LINE_START, events.READING_LINE_END, events.READING_DONE]:
        bus.subscribe(event, lambda data, et=event: track_event(et, data))
    
    # Test data
    test_lines = ["Line 1", "Line 2", "Line 3"]
    
    # Start reading
    session.start(test_lines, mode="auto")
    
    # Wait for completion
    timeout = 5.0
    start_time = time.time()
    while not session.is_done() and (time.time() - start_time) < timeout:
        time.sleep(0.1)
    
    # Verify results
    results.add_test(
        "Auto mode completion",
        session.is_done(),
        f"Session completed: {session.state}"
    )
    
    results.add_test(
        "Auto mode line count",
        session.index == len(test_lines),
        f"Expected {len(test_lines)}, got {session.index}"
    )
    
    results.add_test(
        "READING_START event",
        any(e["type"] == events.READING_START for e in events_received),
        f"Events received: {len(events_received)}"
    )
    
    results.add_test(
        "READING_DONE event",
        any(e["type"] == events.READING_DONE for e in events_received),
        f"Events received: {len(events_received)}"
    )
    
    # Count line events
    line_starts = [e for e in events_received if e["type"] == events.READING_LINE_START]
    line_ends = [e for e in events_received if e["type"] == events.READING_LINE_END]
    
    results.add_test(
        "Correct number of LINE_START events",
        len(line_starts) == len(test_lines),
        f"Expected {len(test_lines)}, got {len(line_starts)}"
    )
    
    results.add_test(
        "Correct number of LINE_END events", 
        len(line_ends) == len(test_lines),
        f"Expected {len(test_lines)}, got {len(line_ends)}"
    )
    
    # Verify request IDs match
    start_ids = [e["data"].get("request_id") for e in line_starts]
    end_ids = [e["data"].get("request_id") for e in line_ends]
    
    results.add_test(
        "Request ID integrity",
        start_ids == end_ids and all(id is not None for id in start_ids),
        f"Start IDs: {start_ids}, End IDs: {end_ids}"
    )


def test_single_mode(results: TestResults):
    """Test ReadingSession in single mode."""
    print("\n--- Testing SINGLE MODE ---")
    
    # Setup
    bus = EventBus()
    voice = create_mock_voice_service(bus)
    session = ReadingSession(bus=bus, voice=voice, mode="single")
    
    # Track events
    events_received = []
    
    def track_event(event_type, data):
        events_received.append({"type": event_type, "data": data})
        print(f"[Bus] Received {event_type}: {data}")
    
    # Subscribe to events
    for event in [events.READING_START, events.READING_LINE_START, events.READING_LINE_END, events.READING_DONE]:
        bus.subscribe(event, lambda data, et=event: track_event(et, data))
    
    # Test data
    test_lines = ["Line 1", "Line 2"]
    
    # Start reading
    session.start(test_lines, mode="single")
    
    # Wait for first line to complete and pause
    time.sleep(0.5)
    
    results.add_test(
        "Single mode pauses after first line",
        session.state == "paused",
        f"State: {session.state}"
    )
    
    # Move to next line
    session.next()
    time.sleep(0.5)
    
    results.add_test(
        "Single mode pauses after second line",
        session.state == "paused",
        f"State: {session.state}"
    )
    
    results.add_test(
        "Single mode index progression",
        session.index == len(test_lines) - 1,
        f"Index: {session.index}, expected: {len(test_lines) - 1}"
    )


def main():
    """Run smoke tests."""
    print("🧪 Running Smoke Tests (No Hardware Required)")
    print("=" * 60)
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    results = TestResults()
    
    # Run tests
    test_auto_mode(results)
    test_single_mode(results)
    
    # Print summary and exit
    success = results.print_summary()
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
