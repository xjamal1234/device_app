"""
Voice service singleton for backward-compatible TTS integration.

This module provides a singleton VoiceService instance that can be shared
across the application, with a delivery callback that integrates with the
existing OutputService layer.
"""

import logging
import tempfile
import os
from pathlib import Path
from typing import Optional, Callable, Dict, Any

from .voice import VoiceService

logger = logging.getLogger("TTSManager")

# Global singleton instance
_voice_service: Optional[VoiceService] = None


def _create_output_delivery(bus=None) -> Callable[[bytes, Dict[str, Any]], None]:
    """
    Create a delivery callback that forwards audio to the OutputService layer.
    
    Strategy:
    1. Try OutputService byte-based methods (if available)
    2. Fallback to temp file + file-based method (if available)
    3. Log warning if no suitable method found
    
    Args:
        bus: Optional EventBus for AUDIO_DONE event emission
    
    Returns:
        Delivery callback function
    """
    
    def delivery_callback(audio_bytes: bytes, meta: Dict[str, Any]) -> None:
        """
        Delivery callback that forwards audio bytes to OutputService.
        
        Args:
            audio_bytes: WAV audio data
            meta: Metadata dictionary with request details
        """
        try:
            # Strategy 1: Try to import and use OutputService directly
            try:
                from ..output_service import OutputService
                
                # Create OutputService with bus for event emission
                output_service = OutputService(bus=bus)
                
                # Check if OutputService has byte-based methods
                if hasattr(output_service, 'play_wav_bytes'):
                    # Try play_wav_bytes method (preferred for WAV data)
                    request_id = meta.get("request_id")
                    output_service.play_wav_bytes(audio_bytes, request_id=request_id)
                    logger.debug(f"Delivered audio via OutputService.play_wav_bytes() (request_id: {request_id})")
                    return
                    
                elif hasattr(output_service, 'play_bytes'):
                    # Try play_bytes method
                    request_id = meta.get("request_id")
                    output_service.play_bytes(audio_bytes, sample_rate=22050, request_id=request_id)
                    logger.debug(f"Delivered audio via OutputService.play_bytes() (request_id: {request_id})")
                    return
                    
                elif hasattr(output_service, 'play_file'):
                    # Fallback to file-based method
                    _deliver_via_temp_file(audio_bytes, meta, "OutputService.play_file", bus)
                    return
                    
            except ImportError:
                # OutputService not available
                pass
            
            # Strategy 2: Temp file fallback with generic file methods
            _deliver_via_temp_file(audio_bytes, meta, "temp_file_fallback", bus)
            
        except Exception as e:
            logger.warning(f"Failed to deliver audio: {e}")
    
    return delivery_callback


def _deliver_via_temp_file(audio_bytes: bytes, meta: Dict[str, Any], method_name: str, bus=None) -> None:
    """
    Deliver audio via temporary file.
    
    Args:
        audio_bytes: WAV audio data
        meta: Metadata dictionary
        method_name: Name of the method being attempted (for logging)
        bus: Optional EventBus for AUDIO_DONE event emission
    """
    # Create temporary WAV file
    fd, temp_path = tempfile.mkstemp(suffix=".wav", prefix="voice_")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(audio_bytes)
        
        # Try to use OutputService with file-based method
        try:
            from ..output_service import OutputService
            output_service = OutputService(bus=bus)
            
            if hasattr(output_service, 'play_file'):
                request_id = meta.get("request_id")
                output_service.play_file(temp_path, request_id=request_id)
                logger.debug(f"Delivered audio via {method_name}({temp_path}) (request_id: {request_id})")
                return
        except Exception as e:
            logger.debug(f"OutputService file method failed: {e}")
        
        # If no suitable method found, log warning with temp file info
        logger.warning(
            f"No suitable OutputService method found. Audio saved to temp file: {temp_path} "
            f"(Key: {meta.get('key', 'custom')}, Lang: {meta.get('lang', 'unknown')}, request_id: {meta.get('request_id')})"
        )
        
    except Exception as e:
        logger.error(f"Failed to create temp file for audio delivery: {e}")


def _resolve_model_paths() -> tuple[str, str]:
    """
    Resolve model paths checking multiple locations.
    
    Returns:
        Tuple of (arabic_model_path, english_model_path)
        
    Raises:
        FileNotFoundError: If models cannot be found in any location
    """
    model_names = {
        "ar": "ar_JO-kareem-low.onnx",
        "en": "en_US-amy-medium.onnx"
    }
    
    resolved_paths = {}
    checked_locations = []
    
    for lang, filename in model_names.items():
        # Check multiple locations in order of preference
        locations_to_check = [
            # 1. Current working directory models/
            Path.cwd() / "models" / filename,
            # 2. Legacy app/services/audio/models/ location
            Path(__file__).parent.parent.parent / "audio" / "models" / filename,
            # 3. Relative to this file's location
            Path(__file__).parent / "models" / filename,
        ]
        
        found = False
        for location in locations_to_check:
            checked_locations.append(str(location))
            if location.exists():
                resolved_paths[lang] = str(location)
                found = True
                break
        
        if not found:
            # Also check for the .json sidecar file
            for location in locations_to_check:
                json_location = location.with_suffix('.onnx.json')
                checked_locations.append(str(json_location))
    
    if len(resolved_paths) != 2:
        # Build detailed error message
        error_msg = "Model files not found. Checked locations:\n"
        for location in checked_locations:
            error_msg += f"  - {location}\n"
        error_msg += "\nPlease ensure the following files exist:\n"
        error_msg += f"  - {model_names['ar']} (and {model_names['ar']}.json)\n"
        error_msg += f"  - {model_names['en']} (and {model_names['en']}.json)\n"
        error_msg += "\nYou can copy them from app/services/audio/models/ to models/"
        
        raise FileNotFoundError(error_msg)
    
    return resolved_paths["ar"], resolved_paths["en"]


def get_voice(delivery: Optional[Callable[[bytes, Dict[str, Any]], None]] = None, bus=None) -> VoiceService:
    """
    Get or create the singleton VoiceService instance.
    
    Args:
        delivery: Optional custom delivery callback. If None, uses OutputService integration.
        bus: Optional EventBus for AUDIO_DONE event emission
        
    Returns:
        VoiceService instance
        
    Raises:
        FileNotFoundError: If model files cannot be found
        Exception: If VoiceService initialization fails
    """
    global _voice_service
    
    if _voice_service is None:
        logger.info("Initializing VoiceService singleton...")
        
        # Resolve model paths
        ar_model_path, en_model_path = _resolve_model_paths()
        
        # Use provided delivery callback or create default one
        if delivery is None:
            delivery = _create_output_delivery(bus)
        
        # Create VoiceService instance
        _voice_service = VoiceService(
            ar_model_path=ar_model_path,
            en_model_path=en_model_path,
            delivery=delivery
        )
        
        logger.info("VoiceService singleton initialized successfully")
    
    return _voice_service


def stop_voice() -> None:
    """
    Stop the singleton VoiceService and clean up resources.
    """
    global _voice_service
    
    if _voice_service is not None:
        logger.info("Stopping VoiceService singleton...")
        _voice_service.stop()
        _voice_service = None
        logger.info("VoiceService singleton stopped")
