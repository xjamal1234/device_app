#!/usr/bin/env python3
"""
Self-test: ALSA integration test for real hardware audio playback.

This test uses the actual OutputService with ALSA to verify end-to-end
audio playback and event flow on real hardware.
"""

import sys
import time
import logging
from pathlib import Path

# Add app directory to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.bus import EventBus
from app.services.audio.voice_singleton import get_voice
from app.services.audio.reading_session import ReadingSession
from app.core import events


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
        print("ALSA INTEGRATION TEST SUMMARY")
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


def test_alsa_integration(results: TestResults):
    """Test ALSA integration with real hardware."""
    print("\n--- Testing ALSA Integration ---")
    
    # Setup
    bus = EventBus()
    
    # Initialize voice service with real OutputService
    try:
        voice = get_voice(bus=bus)
        results.add_test(
            "Voice service initialization",
            True,
            "Voice service created successfully"
        )
    except Exception as e:
        results.add_test(
            "Voice service initialization",
            False,
            f"Failed to create voice service: {e}"
        )
        return
    
    # Create reading session
    session = ReadingSession(bus=bus, voice=voice, mode="single")
    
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
    
    # Test data
    test_lines = ["System is ready.", "مرحبا بك"]
    
    # Start reading
    print(f"[ReadingSession] Starting with {len(test_lines)} lines")
    session.start(test_lines, mode="single")
    
    # Wait for first line to complete
    print("[ReadingSession] Waiting for first line completion...")
    timeout = 10.0
    start_time = time.time()
    
    while len(audio_done_events) < 1 and (time.time() - start_time) < timeout:
        time.sleep(0.1)
    
    results.add_test(
        "First line AUDIO_DONE received",
        len(audio_done_events) >= 1,
        f"Received {len(audio_done_events)} AUDIO_DONE events"
    )
    
    results.add_test(
        "Single mode pauses after first line",
        session.state == "paused",
        f"State: {session.state}"
    )
    
    if len(audio_done_events) > 0:
        first_request_id = audio_done_events[0].get("request_id")
        results.add_test(
            "First line request ID present",
            first_request_id is not None,
            f"Request ID: {first_request_id}"
        )
    
    # Move to next line
    print("[ReadingSession] Moving to next line...")
    session.next()
    
    # Wait for second line to complete
    print("[ReadingSession] Waiting for second line completion...")
    start_time = time.time()
    
    while len(audio_done_events) < 2 and (time.time() - start_time) < timeout:
        time.sleep(0.1)
    
    results.add_test(
        "Second line AUDIO_DONE received",
        len(audio_done_events) >= 2,
        f"Received {len(audio_done_events)} AUDIO_DONE events total"
    )
    
    results.add_test(
        "Single mode pauses after second line",
        session.state == "paused",
        f"State: {session.state}"
    )
    
    # Verify request IDs are unique
    if len(audio_done_events) >= 2:
        request_ids = [e.get("request_id") for e in audio_done_events]
        unique_ids = set(request_ids)
        
        results.add_test(
            "Request IDs are unique",
            len(unique_ids) == len(request_ids),
            f"IDs: {request_ids}"
        )
    
    # Stop session
    session.stop()
    
    results.add_test(
        "Session stops correctly",
        session.state == "idle",
        f"State: {session.state}"
    )
    
    # Verify event sequence
    event_types = [e["type"] for e in events_received]
    
    results.add_test(
        "READING_START event received",
        events.READING_START in event_types,
        f"Event types: {event_types}"
    )
    
    results.add_test(
        "READING_LINE_START events received",
        event_types.count(events.READING_LINE_START) == len(test_lines),
        f"Expected {len(test_lines)}, got {event_types.count(events.READING_LINE_START)}"
    )
    
    results.add_test(
        "READING_LINE_END events received",
        event_types.count(events.READING_LINE_END) == len(test_lines),
        f"Expected {len(test_lines)}, got {event_types.count(events.READING_LINE_END)}"
    )


def main():
    """Run ALSA integration tests."""
    print("🔊 Running ALSA Integration Tests (Hardware Required)")
    print("=" * 60)
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    results = TestResults()
    
    # Run tests
    test_alsa_integration(results)
    
    # Print summary and exit
    success = results.print_summary()
    
    if not success:
        print("\n💡 Troubleshooting Tips:")
        print("- Check if aplay is installed: which aplay")
        print("- Check ALSA devices: aplay -l")
        print("- Check volume: amixer sget Master")
        print("- Check model files are in models/ directory")
    
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
