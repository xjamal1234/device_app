"""Core TTS classes: ITTS protocol, PiperAdapter, and TTSManager."""

import os
import io
import logging
from pathlib import Path
from typing import Protocol
import soundfile as sf
import numpy as np
from piper import PiperVoice

logger = logging.getLogger(__name__)


class ITTS(Protocol):
    """Interface for Text-to-Speech engines."""
    
    def synthesize_bytes(self, text: str) -> bytes:
        """Convert text to WAV audio bytes."""
        ...


class PiperAdapter:
    """Low-level driver for Piper ONNX TTS models."""
    
    def __init__(self, model_path: str):
        """
        Initialize Piper adapter with model file.
        
        Args:
            model_path: Path to the .onnx model file
            
        Raises:
            FileNotFoundError: If model file doesn't exist
            Exception: If model loading fails
        """
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(f"Model file not found: {model_path}")
        
        try:
            self.voice = PiperVoice.load(str(model_path))
            logger.info(f"Successfully loaded Piper model: {model_path}")
        except Exception as e:
            logger.error(f"Failed to load Piper model {model_path}: {e}")
            raise

    def synthesize_bytes(self, text: str) -> bytes:
        """
        Convert text to WAV audio bytes.
        
        Args:
            text: Text to synthesize
            
        Returns:
            WAV audio data as bytes (22050 Hz sample rate)
            
        Raises:
            Exception: If synthesis fails
        """
        try:
            samples = []
            for chunk in self.voice.synthesize(text):
                samples.extend(chunk.audio_float_array)
            arr = np.array(samples, dtype=np.float32)
            buf = io.BytesIO()
            sf.write(buf, arr, samplerate=22050, format='WAV')
            buf.seek(0)
            return buf.getvalue()
        except Exception as e:
            logger.error(f"Failed to synthesize text (length={len(text)}): {e}")
            raise


def is_arabic(text: str) -> bool:
    """
    Detect if text contains Arabic characters using Unicode ranges.
    
    Note: Simple detection - any Arabic character makes the text Arabic.
    TODO: Implement ratio-based detection for mixed-language text.
    
    Args:
        text: Text to analyze
        
    Returns:
        True if text contains Arabic characters, False otherwise
    """
    for ch in text:
        if "\u0600" <= ch <= "\u06FF":
            return True
    return False


class TTSManager:
    """Bilingual TTS manager that routes text to appropriate language engine."""
    
    def __init__(self, ar_engine: ITTS, en_engine: ITTS):
        """
        Initialize TTS manager with Arabic and English engines.
        
        Args:
            ar_engine: TTS engine for Arabic text
            en_engine: TTS engine for English text
        """
        self.ar = ar_engine
        self.en = en_engine
        logger.info("TTSManager initialized with Arabic and English engines")

    def synthesize(self, text: str) -> bytes:
        """
        Convert text to speech using appropriate language engine.
        
        Args:
            text: Text to synthesize
            
        Returns:
            WAV audio data as bytes
        """
        engine = self.ar if is_arabic(text) else self.en
        logger.debug(f"Using {'Arabic' if is_arabic(text) else 'English'} engine for text (length={len(text)})")
        return engine.synthesize_bytes(text)
