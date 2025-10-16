"""
TTS Manager Shim - Backward-compatible interface that delegates to VoiceService.

This module maintains the existing ITTS and TTSManager API while internally
delegating to the new VoiceService system for actual audio synthesis.
"""

import logging
from abc import ABC, abstractmethod

from .voice_singleton import get_voice, stop_voice


class ITTS(ABC):
    """Abstract interface for Text-to-Speech engines."""
    
    @abstractmethod
    def speak(self, text: str, lang: str):
        """Speak the given text in the specified language."""
        pass

    @abstractmethod
    def stop(self):
        """Stop the TTS engine and clean up resources."""
        pass


class TTSManager(ITTS):
    """
    TTS Manager Shim - delegates to VoiceService while maintaining backward compatibility.
    
    This class preserves the exact same API as the original TTSManager but internally
    uses the new VoiceService system for real audio synthesis. All existing code
    that imports and uses TTSManager will continue to work without changes.
    """
    
    def __init__(self):
        """
        Initialize TTS Manager Shim.
        
        Note: The VoiceService singleton is lazily initialized on first speak() call
        to avoid model loading overhead during construction.
        """
        self.logger = logging.getLogger("TTSManager")
        self._voice_service = None
    
    def _get_voice_service(self):
        """Get or initialize the VoiceService singleton."""
        if self._voice_service is None:
            self._voice_service = get_voice()
        return self._voice_service
    
    def speak(self, text: str, lang: str):
        """
        Speak the given text in the specified language.
        
        Delegates to VoiceService.say_text() with the provided language parameter
        to ensure proper language routing.
        
        Args:
            text: Text to synthesize and speak
            lang: Language code ("ar" for Arabic, "en" for English)
        """
        self.logger.debug(f"Delegating speak({text[:50]}..., {lang}) to VoiceService")
        
        try:
            # Get the VoiceService singleton and delegate the call
            voice_service = self._get_voice_service()
            
            # Map language codes to VoiceService format if needed
            # VoiceService expects "ar" and "en", so we pass lang as-is
            voice_service.say_text(text, priority=5, lang=lang)
            
            self.logger.info(f"TTS speaking [{lang}]: {text}")
            
        except Exception as e:
            self.logger.error(f"Failed to delegate speak() to VoiceService: {e}")
            # Fallback to original behavior for debugging
            print(f"[{lang}] {text}")

    def stop(self):
        """
        Stop the TTS engine and clean up resources.
        
        Delegates to the VoiceService singleton stop function which drains
        the speech queue and stops the background worker.
        """
        self.logger.debug("Delegating stop() to VoiceService")
        
        try:
            stop_voice()
            self.logger.info("Stopping TTS")
        except Exception as e:
            self.logger.error(f"Failed to stop VoiceService: {e}")
            print("TTS stopped")
