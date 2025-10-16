from .service import VoiceService
from .orchestrator import AudioOrchestrator, SpeechItem
from .messages import MESSAGES

__all__ = ["VoiceService", "AudioOrchestrator", "SpeechItem", "MESSAGES"]

def create_voice_service(ar_model_path: str, en_model_path: str, delivery):
    """Optional helper; does NOT wire speakers"""
    from .service import VoiceService
    return VoiceService(ar_model_path, en_model_path, delivery)
