"""VoiceService - the main API for feedback TTS system."""

import logging
from pathlib import Path
from typing import Callable, Dict, Any
import uuid

from .tts import PiperAdapter, TTSManager
from .orchestrator import AudioOrchestrator, SpeechItem
from .messages import MESSAGES

logger = logging.getLogger(__name__)


class VoiceService:
    """
    Main voice feedback service - single reusable object for TTS feedback.
    
    This service provides a thread-safe interface for triggering feedback speech
    from anywhere in the system. It handles model loading, text synthesis, and
    delivery via callback without any speaker/hardware dependencies.
    """
    
    def __init__(self, ar_model_path: str, en_model_path: str, 
                 delivery: Callable[[bytes, dict], None],
                 messages: Dict[str, Dict[str, str]] = MESSAGES):
        """
        Initialize voice service with models and delivery callback.
        
        Args:
            ar_model_path: Path to Arabic Piper model (.onnx file)
            en_model_path: Path to English Piper model (.onnx file)
            delivery: Callback function that receives (audio_bytes, meta_dict)
            messages: Dictionary of message keys to bilingual text
            
        Raises:
            FileNotFoundError: If model files don't exist
            Exception: If model loading fails
        """
        # Resolve model paths (support both relative and absolute paths)
        self.ar_model_path = self._resolve_model_path(ar_model_path)
        self.en_model_path = self._resolve_model_path(en_model_path)
        
        # Store configuration
        self.delivery = delivery
        self.messages = messages
        
        # Initialize TTS components
        logger.info("Loading Arabic model...")
        self.ar_adapter = PiperAdapter(self.ar_model_path)
        
        logger.info("Loading English model...")
        self.en_adapter = PiperAdapter(self.en_model_path)
        
        # Create TTS manager
        self.tts_manager = TTSManager(self.ar_adapter, self.en_adapter)
        
        # Create orchestrator
        self.orchestrator = AudioOrchestrator(self.tts_manager, delivery, messages)
        
        logger.info("VoiceService initialized successfully")

    def _resolve_model_path(self, model_path: str) -> str:
        """Resolve model path, checking multiple locations."""
        path = Path(model_path)
        
        # If absolute path, use as-is
        if path.is_absolute():
            return str(path)
        
        # Check if file exists as given
        if path.exists():
            return str(path)
        
        # Check multiple locations in order of preference
        locations_to_check = [
            # 1. Current working directory models/
            Path.cwd() / "models" / path.name,
            # 2. Legacy app/services/audio/models/ location
            Path(__file__).parent.parent.parent / "audio" / "models" / path.name,
            # 3. Relative to this file's location
            Path(__file__).parent / "models" / path.name,
        ]
        
        for location in locations_to_check:
            if location.exists():
                return str(location)
        
        # If still not found, return original path (will fail with clear error)
        return str(path)

    def say_key(self, key: str, *, lang: str | None = None, priority: int = 5) -> None:
        """
        Speak a message by key.
        
        Args:
            key: Message key from messages dictionary
            lang: Optional explicit language ("ar" or "en"), defaults to auto-detect
            priority: Priority level (1-2 critical, 5 normal, 9 low)
        """
        item = SpeechItem(
            key=key,
            lang=lang,
            priority=priority,
            request_id=str(uuid.uuid4())
        )
        self.orchestrator.enqueue(item)
        logger.debug(f"Enqueued key-based speech: {key} (lang={lang}, priority={priority})")

    def say_text(self, text: str, *, priority: int = 5, lang: str | None = None, request_id: str | None = None) -> None:
        """
        Speak custom text directly.
        
        Args:
            text: Text to synthesize and speak
            priority: Priority level (1-2 critical, 5 normal, 9 low)
            lang: Optional explicit language ("ar" or "en"), defaults to auto-detect
            request_id: Optional request ID for tracking (auto-generated if None)
        """
        if request_id is None:
            request_id = str(uuid.uuid4())
            
        item = SpeechItem(
            key="custom",
            text_override=text,
            priority=priority,
            lang=lang,
            request_id=request_id
        )
        self.orchestrator.enqueue(item)
        logger.debug(f"Enqueued text-based speech: {text[:50]}... (priority={priority}, lang={lang}, request_id={request_id})")

    def is_busy(self) -> bool:
        """Check if there are pending speech items in the queue."""
        return self.orchestrator.is_busy()

    def queue_size(self) -> int:
        """Get current queue size."""
        return self.orchestrator.queue_size()

    def stop(self) -> None:
        """Stop the voice service and clean up resources."""
        logger.info("Stopping VoiceService...")
        self.orchestrator.stop()
        logger.info("VoiceService stopped")
