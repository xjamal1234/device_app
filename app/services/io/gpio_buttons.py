"""
GPIO Button Handler for Raspberry Pi 5
=====================================

Hardware capture button support for GPIO 17 with debouncing and thread-safe event handling.
Integrates with existing EventBus architecture to trigger capture routines.

Features:
- GPIO 17 input with internal pull-up resistor
- Debounce handling (50ms) to prevent multiple triggers
- Thread-safe event callbacks
- Graceful error handling for GPIO/camera failures
- Integration with existing QR/OCR pipeline

"""

import logging
import threading
import time
from typing import Optional, Callable
from core.bus import EventBus
from core import events as E

# GPIO imports with fallback for non-Pi environments
try:
    from gpiozero import Button
    GPIO_AVAILABLE = True
except ImportError:
    GPIO_AVAILABLE = False
    Button = None

logger = logging.getLogger(__name__)


class GPIOButtonHandler:
    """
    Hardware button handler for GPIO 17 capture button.
    
    Provides debounced button press detection and integrates with the existing
    EventBus system to trigger capture routines. Handles all button press types:
    - Short press: Single capture
    - Long press: TTS language toggle  
    - Double press: Online mode switch (if internet available)
    
    Thread-safe and designed to work alongside the network monitoring loop.
    """
    
    def __init__(self, bus: EventBus, gpio_pin: int = 17,
                 debounce_ms: int = 50, long_press_ms: int = 1000,
                 capture_handler: Optional[Callable] = None,
                 long_handler: Optional[Callable] = None,
                 double_handler: Optional[Callable] = None):
        """
        Initialize GPIO button handler.
        
        Args:
            bus: EventBus instance for emitting button events
            gpio_pin: GPIO pin number (default: 17)
            debounce_ms: Debounce time in milliseconds
            long_press_ms: Long press threshold in milliseconds
        """
        self.bus = bus
        self.gpio_pin = gpio_pin
        self.debounce_ms = debounce_ms / 1000.0  # Convert to seconds
        self.long_press_ms = long_press_ms / 1000.0

        # Button state tracking
        self._button = None
        self._press_start_time = None
        self._last_press_time = 0.0
        self._double_press_threshold = 0.4  # 400ms for double press
        self._is_pressed = False

        # Thread safety
        self._lock = threading.Lock()
        self._shutdown_event = threading.Event()

        # Optional external handlers for button actions. If provided,
        # these will be called instead of emitting EventBus events.
        self._capture_handler = capture_handler
        self._long_handler = long_handler
        self._double_handler = double_handler

        # Initialize GPIO if available
        self._init_gpio()
    
    def _init_gpio(self) -> None:
        """Initialize GPIO button with error handling."""
        if not GPIO_AVAILABLE:
            logger.warning("GPIO not available - running in simulation mode")
            return
            
        try:
            # Configure GPIO 17 as input with internal pull-up
            self._button = Button(
                self.gpio_pin,
                pull_up=True,  # Internal pull-up resistor
                bounce_time=self.debounce_ms
            )
            
            # Set up event handlers
            self._button.when_pressed = self._on_button_pressed
            self._button.when_released = self._on_button_released
            
            logger.info(f"GPIO button initialized on pin {self.gpio_pin}")
            
        except Exception as e:
            logger.error(f"Failed to initialize GPIO button: {e}")
            self._button = None
    
    def _on_button_pressed(self) -> None:
        """Handle button press event with thread safety."""
        with self._lock:
            if self._shutdown_event.is_set():
                return
                
            self._press_start_time = time.time()
            self._is_pressed = True
            logger.debug("Button pressed - timing started")
    
    def _on_button_released(self) -> None:
        """Handle button release event with press type detection."""
        with self._lock:
            if self._shutdown_event.is_set() or not self._is_pressed:
                return
                
            if self._press_start_time is None:
                return
                
            press_duration = time.time() - self._press_start_time
            self._is_pressed = False
            
            # Determine press type and emit appropriate event
            self._determine_press_type(press_duration)
            
            logger.debug(f"Button released after {press_duration:.3f}s")
    
    def _determine_press_type(self, press_duration: float) -> None:
        """
        Determine button press type and emit appropriate event.
        
        Args:
            press_duration: Duration of button press in seconds
        """
        current_time = time.time()
        
        # Check for double press first
        if current_time - self._last_press_time <= self._double_press_threshold:
            logger.info("Double press detected - requesting online mode")
            if self._double_handler:
                try:
                    self._double_handler()
                except Exception as e:
                    logger.error("Double handler error: %s", e)
            else:
                self.bus.emit(E.BTN_CAPTURE_DOUBLE)

            self._last_press_time = current_time
            return

        # Determine single press type
        if press_duration >= self.long_press_ms:
            logger.info("Long press detected - toggling TTS language")
            if self._long_handler:
                try:
                    self._long_handler()
                except Exception as e:
                    logger.error("Long handler error: %s", e)
            else:
                self.bus.emit(E.BTN_CAPTURE_LONG)
        else:
            logger.info("Short press detected - triggering capture")
            if self._capture_handler:
                try:
                    self._capture_handler()
                except Exception as e:
                    logger.error("Capture handler error: %s", e)
            else:
                self.bus.emit(E.BTN_CAPTURE_SHORT)

        self._last_press_time = current_time
    
    def start(self) -> None:
        """Start the button handler (GPIO already active via callbacks)."""
        if self._button is None:
            logger.warning("Button handler started but GPIO not available")
            return
            
        logger.info("GPIO button handler started")
    
    def stop(self) -> None:
        """Stop the button handler and cleanup resources."""
        with self._lock:
            self._shutdown_event.set()
            
        if self._button is not None:
            try:
                # Cleanup GPIO resources
                self._button.close()
                logger.info("GPIO button handler stopped")
            except Exception as e:
                logger.error(f"Error stopping button handler: {e}")
    
    def is_available(self) -> bool:
        """Check if GPIO button is available and functional."""
        return self._button is not None and not self._shutdown_event.is_set()
    
    def simulate_press(self, press_type: str = "short") -> None:
        """
        Simulate button press for testing (when GPIO not available).
        
        Args:
            press_type: Type of press to simulate ("short", "long", "double")
        """
        if GPIO_AVAILABLE and self._button is not None:
            logger.warning("GPIO available - use physical button instead of simulation")
            return
            
        logger.info(f"Simulating {press_type} button press")
        
        if press_type == "short":
            self.bus.emit(E.BTN_CAPTURE_SHORT)
        elif press_type == "long":
            self.bus.emit(E.BTN_CAPTURE_LONG)
        elif press_type == "double":
            self.bus.emit(E.BTN_CAPTURE_DOUBLE)


class ButtonEventLogger:
    """
    Utility class for logging button events and system state.
    
    Provides structured logging for button events, capture initiation,
    QR/OCR routing, and error states as required.
    """
    
    def __init__(self, logger_name: str = "ButtonEvents"):
        self.logger = logging.getLogger(logger_name)
    
    def log_button_event(self, event_type: str, details: str = "") -> None:
        """Log button event with structured format."""
        self.logger.info(f"BUTTON_EVENT: {event_type} - {details}")
    
    def log_capture_initiated(self, source: str = "button") -> None:
        """Log capture initiation."""
        self.logger.info(f"CAPTURE_INITIATED: {source}")
    
    def log_qr_detected(self, qr_type: str) -> None:
        """Log QR code detection."""
        self.logger.info(f"QR_DETECTED: {qr_type}")
    
    def log_ocr_routed(self, line_count: int) -> None:
        """Log OCR processing."""
        self.logger.info(f"OCR_ROUTED: {line_count} lines extracted")
    
    def log_error(self, error_type: str, error_msg: str) -> None:
        """Log error with structured format."""
        self.logger.error(f"ERROR: {error_type} - {error_msg}")


# Factory function for easy integration
def create_gpio_button_handler(bus: EventBus, gpio_pin: int = 17,
                               capture_handler: Optional[Callable] = None,
                               long_handler: Optional[Callable] = None,
                               double_handler: Optional[Callable] = None) -> GPIOButtonHandler:
    """
    Factory function to create and configure GPIO button handler.
    
    Args:
        bus: EventBus instance
        gpio_pin: GPIO pin number (default: 17)
        
    Returns:
        Configured GPIOButtonHandler instance
    """
    return GPIOButtonHandler(bus, gpio_pin,
                             capture_handler=capture_handler,
                             long_handler=long_handler,
                             double_handler=double_handler)

