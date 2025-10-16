"""
ReadingSession - Event-based state machine for reading OCR lines with TTS.

This module provides a ReadingSession class that manages the playback of OCR-detected
text lines through the TTS system, with support for both automatic and manual modes.
"""

import logging
import json
import uuid
from typing import List, Optional, Any
from pathlib import Path

from app.core import events



class ReadingSession:
    """
    Event-based state machine for reading OCR lines with TTS.
    
    Manages the sequential playback of text lines through the voice synthesis system,
    with support for automatic progression and manual navigation controls.
    """
    
    def __init__(self, bus, voice, mode: str = "auto"):
        """
        Initialize reading session.
        
        Args:
            bus: EventBus for receiving AUDIO_DONE events and emitting reading events
            voice: VoiceService instance for text synthesis
            mode: Initial mode - "auto" (continuous) or "single" (step-by-step)
        """
        self.bus = bus
        self.voice = voice
        self.logger = logging.getLogger("ReadingSession")
        
        # State management
        self.state = "idle"  # idle, reading, paused, done
        self.mode = mode  # auto, single
        self.index = 0
        self.lines: List[str] = []
        self.last_request_id: Optional[str] = None
        
        # Subscribe to AUDIO_DONE events
        if self.bus:
            self.bus.subscribe(events.AUDIO_DONE, self._on_audio_done)
            self.logger.debug("Subscribed to AUDIO_DONE events")
    
    def start(self, lines: List[str], mode: str = "auto") -> None:
        """
        Start reading session with given lines.
        
        Args:
            lines: List of text lines to read
            mode: Reading mode - "auto" (continuous) or "single" (step-by-step)
        """
        self.lines = lines or []
        self.index = 0
        self.state = "reading"
        self.mode = mode
        self.last_request_id = None
        
        self.logger.info(f"Starting reading session with {len(self.lines)} lines in {mode} mode")
        
        # Emit READING_START event
        if self.bus:
            self.bus.emit(events.READING_START, {
                "total_lines": len(self.lines),
                "mode": self.mode
            })
        
        # Start with first line
        self.play_current()
    
    def play_current(self) -> None:
        """Play the current line or mark as done if out of range."""
        # Check if we're out of range
        if self.index >= len(self.lines):
            self.state = "done"
            self.logger.info("Reading session completed - no more lines")
            
            # Emit READING_DONE event
            if self.bus:
                self.bus.emit(events.READING_DONE, {
                    "total_lines": len(self.lines),
                    "completed_lines": self.index
                })
            return
        
        # Get current line
        line_text = self.lines[self.index].strip()
        if not line_text:
            # Skip empty lines
            self.logger.debug(f"Skipping empty line at index {self.index}")
            self.index += 1
            self.play_current()
            return
        
        # Generate request ID for tracking
        self.last_request_id = str(uuid.uuid4())
        
        # Emit READING_LINE_START event
        if self.bus:
            self.bus.emit(events.READING_LINE_START, {
                "line_index": self.index,
                "line_text": line_text,
                "request_id": self.last_request_id,
                "total_lines": len(self.lines)
            })
        
        try:
            # Speak the line with request ID
            self.voice.say_text(line_text, priority=5, request_id=self.last_request_id)
            self.logger.debug(f"Playing line {self.index + 1}/{len(self.lines)}: {line_text[:50]}...")
            
        except Exception as e:
            self.logger.error(f"Failed to speak line {self.index}: {e}")
            
            # Handle error based on mode
            if self.mode == "auto":
                # Auto mode: skip to next line
                self.index += 1
                self.play_current()
            else:
                # Single mode: pause and wait for user action
                self.state = "paused"
                self.logger.info("Reading paused due to error - waiting for user action")
    
    def pause(self) -> None:
        """Pause the reading session."""
        if self.state == "reading":
            self.state = "paused"
            self.logger.info("Reading session paused")
    
    def resume(self) -> None:
        """Resume reading from current line."""
        if self.state == "paused":
            self.state = "reading"
            self.logger.info("Reading session resumed")
            self.play_current()
    
    def next(self) -> None:
        """Move to next line and play it."""
        if self.index < len(self.lines) - 1:
            self.index += 1
            self.state = "reading"
            self.logger.debug(f"Moving to next line: {self.index + 1}/{len(self.lines)}")
            self.play_current()
        else:
            self.logger.debug("Already at last line")
    
    def prev(self) -> None:
        """Move to previous line and play it."""
        if self.index > 0:
            self.index -= 1
            self.state = "reading"
            self.logger.debug(f"Moving to previous line: {self.index + 1}/{len(self.lines)}")
            self.play_current()
        else:
            self.logger.debug("Already at first line")
    
    def stop(self) -> None:
        """Stop reading session and return to idle state."""
        self.state = "idle"
        self.index = 0
        self.lines = []
        self.last_request_id = None
        self.logger.info("Reading session stopped")
    
    def is_done(self) -> bool:
        """Check if reading session is completed."""
        return self.state == "done"
    
    def _on_audio_done(self, event_data: dict) -> None:
        """
        Handle AUDIO_DONE events to advance reading.
        
        Args:
            event_data: Event data containing request_id
        """
        request_id = event_data.get("request_id")
        
        # Only respond to our own request
        if request_id != self.last_request_id:
            return
        
        self.logger.debug(f"Audio done for request_id: {request_id}")
        
        # Emit READING_LINE_END event
        if self.bus:
            self.bus.emit(events.READING_LINE_END, {
                "line_index": self.index,
                "request_id": request_id,
                "total_lines": len(self.lines)
            })
        
        # Advance based on mode
        if self.mode == "auto":
            # Auto mode: advance to next line
            self.index += 1
            self.play_current()
        else:
            # Single mode: pause and wait for user action
            self.state = "paused"
            self.logger.debug("Single mode: paused after line completion")


def load_lines_from_json(path: str) -> List[str]:
    """
    Load text lines from OCR JSON file.
    
    Args:
        path: Path to JSON file with OCR results
        
    Returns:
        List of non-empty text lines
        
    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file is not valid JSON
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    lines = data.get("lines", [])
    # Filter out empty lines and convert to strings
    return [str(x).strip() for x in lines if str(x).strip()]
