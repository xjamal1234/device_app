"""Event-driven audio orchestration with priority queueing."""

import queue
import threading
import logging
import itertools
import uuid
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Dict, Any, Callable

from .tts import TTSManager
from .messages import MESSAGES

logger = logging.getLogger(__name__)


@dataclass
class SpeechItem:
    """Represents a speech request with priority and language options."""
    
    key: str                     # Message key, e.g., "login.success"
    lang: str | None = None      # Optional explicit language ("ar" / "en")
    text_override: str | None = None  # If provided, ignore key lookup
    priority: int = 5            # 1-2 critical, 5 normal, 9 low
    request_id: str = None       # Unique identifier for this request


class AudioOrchestrator:
    """Event-driven audio service with priority queue and background processing."""
    
    def __init__(self, tts: TTSManager, delivery: Callable[[bytes, dict], None], 
                 messages: Dict[str, Dict[str, str]] = MESSAGES):
        """
        Initialize audio orchestrator.
        
        Args:
            tts: TTSManager instance for speech synthesis
            delivery: Callback function that receives (audio_bytes, meta_dict)
            messages: Dictionary of message keys to bilingual text
        """
        self.tts = tts
        self.delivery = delivery
        self.messages = messages
        # Store (priority, counter, item) so items with same priority don't get compared
        self.q: "queue.PriorityQueue[tuple[int, int, SpeechItem]]" = queue.PriorityQueue()
        self._stop = False
        self._counter = itertools.count()  # monotonic tie-breaker
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()
        logger.info("AudioOrchestrator initialized with background worker")

    def enqueue(self, item: SpeechItem) -> None:
        """
        Add a speech item to the priority queue.
        
        Args:
            item: SpeechItem to be processed
        """
        # Generate request ID if not provided
        if item.request_id is None:
            item.request_id = str(uuid.uuid4())
            
        # Lower number = higher priority; counter prevents SpeechItem comparisons
        self.q.put((item.priority, next(self._counter), item))
        logger.debug(f"Enqueued speech item: {item.key} (priority={item.priority}, id={item.request_id})")

    def _resolve_text(self, item: SpeechItem) -> str:
        """
        Resolve speech item to actual text.
        
        Args:
            item: SpeechItem to resolve
            
        Returns:
            Resolved text, empty string if not found
        """
        # Use text override if provided
        if item.text_override:
            return item.text_override
        
        # Look up in messages dictionary
        entry = self.messages.get(item.key, {})
        
        # Determine language preference
        lang = item.lang or "ar"  # Default to Arabic
        
        # Try preferred language first, then fallback to English
        text = entry.get(lang) or entry.get("en")
        
        if not text:
            logger.warning(f"No text found for key '{item.key}' with language '{lang}'")
            return ""
        
        return text

    def _create_meta(self, item: SpeechItem, text: str, audio_bytes: bytes) -> dict:
        """Create metadata dictionary for delivery callback."""
        return {
            "key": item.key if not item.text_override else None,
            "lang": item.lang or ("ar" if is_arabic(text) else "en"),
            "priority": item.priority,
            "text_length": len(text),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "sample_rate": 22050,
            "content_type": "audio/wav",
            "request_id": item.request_id
        }

    def _run(self) -> None:
        """Background worker that processes speech queue."""
        logger.info("AudioOrchestrator worker started")
        
        while not self._stop:
            try:
                # Get next item from queue (blocking) - unpack all three values
                _, _, item = self.q.get()
                
                # Process the speech item
                text = self._resolve_text(item)
                if text:
                    logger.debug(f"Processing: {text[:50]}... (key={item.key}, priority={item.priority}, id={item.request_id})")
                    
                    try:
                        # Synthesize audio
                        audio_bytes = self.tts.synthesize(text)
                        
                        # Create metadata
                        meta = self._create_meta(item, text, audio_bytes)
                        
                        # Deliver to callback
                        self.delivery(audio_bytes, meta)
                        
                        logger.debug(f"Delivered audio: {len(audio_bytes)} bytes (id={item.request_id})")
                        
                    except Exception as e:
                        logger.error(f"Synthesis/delivery failed for item {item.request_id}: {e}")
                        # Continue processing other items
                else:
                    logger.warning(f"Skipping empty text for key: {item.key} (id={item.request_id})")
                
            except Exception as e:
                logger.error(f"Error processing speech item: {e}")
            finally:
                # Always mark task as done
                self.q.task_done()

        logger.info("AudioOrchestrator worker stopped")

    def stop(self) -> None:
        """Stop the background worker and clean up."""
        logger.info("Stopping AudioOrchestrator...")
        self._stop = True
        
        # Wait for current queue to drain
        self.q.join()
        
        # Wait for worker thread to finish
        if self._worker.is_alive():
            self._worker.join(timeout=5.0)
            
        logger.info("AudioOrchestrator stopped")

    def is_busy(self) -> bool:
        """Check if there are pending speech items."""
        return not self.q.empty()

    def queue_size(self) -> int:
        """Get current queue size."""
        return self.q.qsize()


def is_arabic(text: str) -> bool:
    """Detect if text contains Arabic characters."""
    for ch in text:
        if "\u0600" <= ch <= "\u06FF":
            return True
    return False
