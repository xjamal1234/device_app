"""
Simplified Offline Mode - handles offline operations
"""
from services.vision.qr_detector import classify_frame
import logging
from typing import List, Optional
from services.camera.camera import Camera
from services.vision.ocr import run_ocr_placeholder
from core import events as E
from core import config as C
import time

logger = logging.getLogger(__name__)

class OfflineMode:
    """Simplified offline mode handler"""
    
    def __init__(self, deps):
        self.bus = deps.bus
        self.tts = deps.tts
        self.session_store = deps.session_store
        self.camera = deps.camera
        self.network_manager = deps.network_manager
        
        self.lines: List[str] = []
        self.line_index: int = 0
        self.paused: bool = False
        self.busy_with_capture: bool = False
        
    def name(self) -> str:
        return "offline"
        
    def start(self):
        """Start offline mode"""
        logger.info("Starting offline mode")
        
        # Load saved state
        state = self.session_store.load_state(default={"lineIndex": 0})
        self.line_index = int(state.get("lineIndex", 0))
        
        # Subscribe to events
        self.bus.subscribe(E.BTN_NEXT_SHORT, self._on_next)
        self.bus.subscribe(E.BTN_PREV_SHORT, self._on_prev)
        self.bus.subscribe(E.BTN_NEXT_LONG, self._on_resume)
        self.bus.subscribe(E.BTN_PREV_LONG, self._on_pause)
        self.bus.subscribe(E.OCR_DONE, self._on_ocr_done)
        self.bus.subscribe(E.OCR_EMPTY, self._on_ocr_empty)
        
        # Announce offline mode
        try:
            self.tts.speak("Offline mode")
        except Exception as e:
            logger.error("Failed to announce offline mode: %s", e)
            
    def stop(self):
        """Stop offline mode"""
        logger.info("Stopping offline mode")
        try:
            self.tts.stop()
        except Exception as e:
            logger.error("Failed to stop TTS: %s", e)
            
    def _on_capture(self, _data=None):
        """Handle capture button press"""
        if self.paused or self.busy_with_capture:
            return
            
        self.busy_with_capture = True
        logger.info("Capture button pressed in offline mode")
        
        try:
            if self.camera is None:
                logger.warning("No camera available")
                self.busy_with_capture = False
                return
                
            # Optional delay before capturing
            try:
                delay_s = float(getattr(C, "CAPTURE_DELAY_S", 0.0))
                if delay_s > 0:
                    time.sleep(delay_s)
            except Exception as e:
                logger.warning("Failed to apply capture delay: %s", e)
                
            # Capture frame
            frame = self.camera.capture()
            if frame is None:
                logger.warning("Failed to capture frame")
                self.busy_with_capture = False
                return
                
            # First check for QR code
            if self.network_manager:
                decision = self.network_manager.handle_qr_frame(frame)
                
                if decision.kind == "wifi_qr":
                    logger.info("QR code detected in offline mode - handled by network manager")
                    self.busy_with_capture = False
                    return
            
            # Process with OCR if no QR code detected or no network manager
            logger.info("No QR detected, processing with OCR")
            lines = run_ocr_placeholder(frame)
            if lines:
                self.bus.emit(E.OCR_DONE, {"lines": lines})
            else:
                self.bus.emit(E.OCR_EMPTY, {})
                
        except Exception as e:
            logger.error("Capture error in offline mode: %s", e)
            self.busy_with_capture = False
            
    def _on_ocr_done(self, data):
        """Handle OCR completion"""
        lines = (data or {}).get("lines") or []
        if not lines:
            return
            
        self.lines = lines
        self.line_index = min(self.line_index, len(self.lines) - 1) if self.lines else 0
        self._read_current_line()
        self._save_state()
        self.busy_with_capture = False
        
    def _on_ocr_empty(self, _data=None):
        """Handle empty OCR result"""
        logger.info("OCR returned no text")
        self.busy_with_capture = False
        
    def _on_next(self, _data=None):
        """Handle next button"""
        if not self.lines or self.paused:
            return
            
        if self.line_index < len(self.lines) - 1:
            self.line_index += 1
            self._read_current_line()
            self._save_state()
        else:
            logger.debug("Already at last line")
            
    def _on_prev(self, _data=None):
        """Handle previous button"""
        if not self.lines or self.paused:
            return
            
        if self.line_index > 0:
            self.line_index -= 1
            self._read_current_line()
            self._save_state()
        else:
            logger.debug("Already at first line")
            
    def _on_pause(self, _data=None):
        """Handle pause"""
        logger.info("Pausing offline mode")
        self.paused = True
        try:
            self.tts.stop()
        except Exception as e:
            logger.error("Failed to stop TTS on pause: %s", e)
            
    def _on_resume(self, _data=None):
        """Handle resume"""
        logger.info("Resuming offline mode")
        self.paused = False
        self._read_current_line()
        
    def _read_current_line(self):
        """Read current line with TTS"""
        if not self.lines or self.paused:
            return
            
        if self.line_index >= len(self.lines):
            logger.warning("Line index out of bounds")
            return
            
        line = self.lines[self.line_index]
        logger.debug("Reading line %d: %s", self.line_index, line[:50])
        try:
            self.tts.speak(line)
        except Exception as e:
            logger.error("TTS error in offline mode: %s", e)
            
    def _save_state(self):
        """Save current state"""
        try:
            self.session_store.save_state({"mode": "offline", "lineIndex": self.line_index})
            logger.debug("State saved: line_index=%d", self.line_index)
        except Exception as e:
            logger.error("Failed to save state: %s", e)