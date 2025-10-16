"""
Button Handler - Manages button actions for different modes
"""
import logging
from typing import Optional
from services.vision.ocr import run_ocr_placeholder
from core import events as E
from core.dependencies import Dependencies

logger = logging.getLogger(__name__)

class ButtonHandler:
    def __init__(self, deps: Dependencies):
        self.deps = deps
        self.current_mode = None
        self.busy_with_capture = False

    def set_mode(self, mode: str):
        """Set the current mode (online/offline)"""
        self.current_mode = mode
        logger.info(f"Button handler switched to {mode} mode")

    def handle_capture_press(self, _data=None):
        """Handle capture button press based on current mode"""
        if self.busy_with_capture:
            logger.debug("Already processing a capture - ignoring")
            return

        if not self.deps.camera:
            logger.warning("No camera available")
            return

        self.busy_with_capture = True
        try:
            if self.current_mode == "offline":
                self._handle_offline_capture()
            elif self.current_mode == "online":
                self._handle_online_capture()
            else:
                logger.warning(f"Unknown mode: {self.current_mode}")
        finally:
            self.busy_with_capture = False

    def _handle_offline_capture(self):
        """Handle capture in offline mode"""
        try:
            logger.info("Processing capture in offline mode")
            
            # First check for QR code
            frame = self.deps.camera.capture()
            if frame is None:
                logger.warning("Failed to capture frame")
                return

            if self.deps.network_manager:
                decision = self.deps.network_manager.handle_qr_frame(frame)
                if decision and decision.kind == "wifi_qr":
                    logger.info("QR code detected in offline mode")
                    return

            # If no QR or no network manager, process with OCR
            logger.info("No QR detected, processing with OCR")
            lines = run_ocr_placeholder(frame)
            if lines is not None and len(lines) > 0:
                self.deps.bus.emit(E.OCR_DONE, {"lines": lines})
            else:
                self.deps.bus.emit(E.OCR_EMPTY, {})
        except Exception as e:
            logger.error("Error in offline capture: %s", e)

    def _handle_online_capture(self):
        """Handle capture in online mode"""
        try:
            logger.info("Processing capture in online mode")
            
            frame = self.deps.camera.capture()
            if frame is None:
                logger.warning("Failed to capture frame")
                return

            # In online mode, directly process with OCR
            lines = run_ocr_placeholder(frame)
            if lines is not None and len(lines) > 0:
                self.deps.bus.emit(E.OCR_DONE, {"lines": lines})
            else:
                self.deps.bus.emit(E.OCR_EMPTY, {})
        except Exception as e:
            logger.error("Error in online capture: %s", e)