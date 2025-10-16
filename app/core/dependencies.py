from typing import Optional
from services.camera.camera import Camera

class Dependencies:
    def __init__(self, bus, tts, session_store, camera: Optional[Camera], network_manager):
        self.bus = bus
        self.tts = tts
        self.session_store = session_store
        self.camera = camera
        self.network_manager = network_manager