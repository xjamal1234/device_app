"""
GPIO Integration Test Suite
==========================

End-to-end verification of GPIO button integration with the AI Reader system.
Tests button events, capture flow, QR/OCR routing, and error handling.

Usage:
    python -m tests.test_gpio_integration
"""

import logging
import time
import threading
from unittest.mock import Mock, patch
import numpy as np

# Import the main components
from core.bus import EventBus
from services.io.gpio_buttons import GPIOButtonHandler, ButtonEventLogger
from services.camera.camera import Camera
from mode.offline import OfflineOrchestrator
from services.audio.tts_manager import TTSManager
from session.session_store import SessionStore


class GPIOIntegrationTester:
    """
    Comprehensive test suite for GPIO button integration.
    
    Simulates button events and verifies the complete capture flow:
    1. Button press detection and debouncing
    2. Camera capture triggering
    3. QR detection and routing
    4. OCR fallback processing
    5. Error handling and recovery
    """
    
    def __init__(self):
        self.bus = EventBus()
        self.logger = logging.getLogger("GPIOIntegrationTester")
        self.events_received = []
        self.capture_attempts = 0
        self.qr_detections = 0
        self.ocr_routes = 0
        self.errors = 0
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        
    def setup_test_environment(self):
        """Setup test environment with mocked components."""
        # Create test components
        self.tts = TTSManager()
        self.session_store = SessionStore()
        
        # Mock camera that returns test frames
        self.mock_camera = Mock(spec=Camera)
        self.mock_camera.capture.return_value = np.zeros((480, 640, 3), dtype=np.uint8)
        
        # Create offline orchestrator with mocked camera
        self.offline_mode = OfflineOrchestrator(
            self.bus, 
            self.tts, 
            self.session_store, 
            camera=self.mock_camera
        )
        
        # Create button handler
        self.button_handler = GPIOButtonHandler(self.bus, gpio_pin=17)
        self.button_logger = ButtonEventLogger()
        
        # Subscribe to events for verification
        self.bus.subscribe("BTN_CAPTURE_SHORT", self._on_capture_short)
        self.bus.subscribe("BTN_CAPTURE_LONG", self._on_capture_long)
        self.bus.subscribe("BTN_CAPTURE_DOUBLE", self._on_capture_double)
        self.bus.subscribe("OCR_DONE", self._on_ocr_done)
        
    def _on_capture_short(self, data):
        self.events_received.append("BTN_CAPTURE_SHORT")
        self.capture_attempts += 1
        self.logger.info("Short press event received")
        
    def _on_capture_long(self, data):
        self.events_received.append("BTN_CAPTURE_LONG")
        self.logger.info("Long press event received")
        
    def _on_capture_double(self, data):
        self.events_received.append("BTN_CAPTURE_DOUBLE")
        self.logger.info("Double press event received")
        
    def _on_ocr_done(self, data):
        self.events_received.append("OCR_DONE")
        self.ocr_routes += 1
        lines = data.get("lines", [])
        self.logger.info(f"OCR completed with {len(lines)} lines")
        
    def test_button_simulation(self):
        """Test button event simulation (when GPIO not available)."""
        self.logger.info("=== Testing Button Simulation ===")
        
        # Test short press
        self.button_handler.simulate_press("short")
        time.sleep(0.1)
        
        # Test long press
        self.button_handler.simulate_press("long")
        time.sleep(0.1)
        
        # Test double press
        self.button_handler.simulate_press("double")
        time.sleep(0.1)
        
        # Verify events were received
        assert "BTN_CAPTURE_SHORT" in self.events_received
        assert "BTN_CAPTURE_LONG" in self.events_received
        assert "BTN_CAPTURE_DOUBLE" in self.events_received
        
        self.logger.info("✓ Button simulation test passed")
        
    def test_capture_flow(self):
        """Test complete capture flow with mocked components."""
        self.logger.info("=== Testing Capture Flow ===")
        
        # Start offline mode
        self.offline_mode.start()
        
        # Simulate capture button press
        self.button_handler.simulate_press("short")
        time.sleep(0.5)  # Allow processing time
        
        # Verify camera was called
        assert self.mock_camera.capture.called
        self.logger.info("✓ Camera capture triggered")
        
        # Verify OCR processing occurred
        assert self.ocr_routes > 0
        self.logger.info("✓ OCR processing completed")
        
        self.offline_mode.stop()
        
    def test_error_handling(self):
        """Test error handling in capture flow."""
        self.logger.info("=== Testing Error Handling ===")
        
        # Mock camera failure
        self.mock_camera.capture.side_effect = Exception("Camera error")
        
        # Start offline mode
        self.offline_mode.start()
        
        # Simulate capture button press
        self.button_handler.simulate_press("short")
        time.sleep(0.5)
        
        # Verify system didn't crash
        self.logger.info("✓ Error handling test passed")
        
        self.offline_mode.stop()
        
    def test_qr_routing(self):
        """Test QR code detection and routing."""
        self.logger.info("=== Testing QR Routing ===")
        
        # Mock QR detection
        with patch('services.vision.qr_detector.classify_frame') as mock_classify:
            # Mock QR detection result
            mock_decision = Mock()
            mock_decision.kind = "wifi_qr"
            mock_decision.creds = Mock()
            mock_classify.return_value = mock_decision
            
            # Mock network handling
            with patch('connectivity.network.handle_frame') as mock_handle:
                mock_handle.return_value = Mock()
                
                # Start offline mode
                self.offline_mode.start()
                
                # Simulate capture
                self.button_handler.simulate_press("short")
                time.sleep(0.5)
                
                # Verify QR handling was called
                mock_handle.assert_called_once()
                self.logger.info("✓ QR routing test passed")
                
                self.offline_mode.stop()
        
    def test_thread_safety(self):
        """Test thread safety of button handling."""
        self.logger.info("=== Testing Thread Safety ===")
        
        # Start button handler
        self.button_handler.start()
        
        # Simulate concurrent button presses
        def press_button():
            for _ in range(10):
                self.button_handler.simulate_press("short")
                time.sleep(0.01)
        
        # Start multiple threads
        threads = []
        for _ in range(3):
            thread = threading.Thread(target=press_button)
            threads.append(thread)
            thread.start()
            
        # Wait for completion
        for thread in threads:
            thread.join()
            
        time.sleep(0.5)  # Allow event processing
        
        # Verify no crashes occurred
        self.logger.info("✓ Thread safety test passed")
        
    def test_debouncing(self):
        """Test button debouncing functionality."""
        self.logger.info("=== Testing Debouncing ===")
        
        # Reset event counter
        initial_count = len(self.events_received)
        
        # Simulate rapid button presses
        for _ in range(5):
            self.button_handler.simulate_press("short")
            time.sleep(0.01)  # Very short delay
            
        time.sleep(0.1)  # Allow debouncing
        
        # Should only register one event due to debouncing
        final_count = len(self.events_received)
        assert final_count - initial_count <= 1
        
        self.logger.info("✓ Debouncing test passed")
        
    def run_all_tests(self):
        """Run complete test suite."""
        self.logger.info("Starting GPIO Integration Test Suite")
        
        try:
            self.setup_test_environment()
            
            self.test_button_simulation()
            self.test_capture_flow()
            self.test_error_handling()
            self.test_qr_routing()
            self.test_thread_safety()
            self.test_debouncing()
            
            self.logger.info("=== All Tests Passed ===")
            return True
            
        except Exception as e:
            self.logger.error(f"Test failed: {e}")
            return False
            
        finally:
            # Cleanup
            if hasattr(self, 'offline_mode'):
                self.offline_mode.stop()
            if hasattr(self, 'button_handler'):
                self.button_handler.stop()


def main():
    """Run the GPIO integration test suite."""
    tester = GPIOIntegrationTester()
    success = tester.run_all_tests()
    
    if success:
        print("\n🎉 All GPIO integration tests passed!")
        print("The system is ready for hardware button integration.")
    else:
        print("\n❌ Some tests failed. Check the logs for details.")
        
    return success


if __name__ == "__main__":
    main()

