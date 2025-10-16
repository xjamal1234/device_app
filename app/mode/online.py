"""
Simplified Online Mode - handles online operations
"""
import logging
from core import events as E

logger = logging.getLogger(__name__)

class OnlineMode:
    """Simplified online mode handler"""
    
    def __init__(self, deps):
        self.bus = deps.bus
        self.tts = deps.tts
        self.session_store = deps.session_store
        self.camera = deps.camera
        self.network_manager = deps.network_manager
        
    def name(self) -> str:
        return "online"
        
    def start(self):
        """Start online mode"""
        logger.info("Starting online mode")
        
        # Subscribe to events
        self.bus.subscribe(E.BTN_CAPTURE_LONG, self._on_capture_long)
        self.bus.subscribe(E.BTN_CAPTURE_DOUBLE, self._on_capture_double)
        
        # Announce online mode
        try:
            self.tts.speak("Online mode")
        except Exception:
            pass
            
    def stop(self):
        """Stop online mode"""
        logger.info("Stopping online mode")
        try:
            self.tts.stop()
        except Exception:
            pass
            
    def _on_capture(self, _data=None):
        """Handle capture button press in online mode"""
        logger.info("Capture button pressed in online mode")
        
        try:
            # In online mode, directly process with OCR
            from services.vision.ocr import run_ocr_placeholder
            from core import events as E
            
            if self.camera is None:
                logger.warning("No camera available in online mode")
                return
                
            # Capture frame
            frame = self.camera.capture()
            
            if frame is not None:
                logger.info("Processing image with OCR in online mode")
                lines = run_ocr_placeholder(frame)
                if lines:
                    self.bus.emit(E.OCR_DONE, {"lines": lines})
                else:
                    self.bus.emit(E.OCR_EMPTY, {})
            else:
                logger.warning("Failed to capture frame in online mode")
                
        except Exception as e:
            logger.error("Capture error in online mode: %s", e)
        
    def _on_capture_long(self, _data=None):
        """Handle long capture press in online mode"""
        logger.info("Long capture press in online mode")
        # TODO: Implement online-specific long press functionality
        
    def _on_capture_double(self, _data=None):
        """Handle double capture press in online mode"""
        logger.info("Double capture press in online mode")
        # TODO: Implement online-specific double press functionality
