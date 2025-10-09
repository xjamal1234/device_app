import logging, threading, time
from core.bus import EventBus
from core.config import APP_NAME
from core.events import (
    BTN_CAPTURE_SHORT, BTN_CAPTURE_LONG, BTN_CAPTURE_DOUBLE,
    BTN_NEXT_SHORT, BTN_PREV_SHORT, BTN_NEXT_LONG, BTN_PREV_LONG,
    NET_ONLINE, NET_OFFLINE, NET_SCAN_TICK,
)
from session.session_store import SessionStore
from mode.mode_manger import ModeManager
from services.audio.tts_manager import TTSManager
from services.camera.camera import Camera
from services.io.gpio_buttons import create_gpio_button_handler, ButtonEventLogger
from connectivity.network import handle_frame, is_online, scan
from services.vision.qr_detector import classify_frame
from services.vision.ocr import run_ocr_placeholder
from mode.online import OnlineOrchestrator
from mode.offline import OfflineOrchestrator



def main():
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(APP_NAME)
    logger.info("Starting AI Reader System")

    bus = EventBus()
    session_store = SessionStore()

    # Minimal TTS via TTSManager
    tts = TTSManager()
    
    # Button event logger for structured logging
    button_logger = ButtonEventLogger()

    # Orchestrators
    offline_mode = OfflineOrchestrator(bus, tts, session_store, camera=Camera(bus))
    online_mode = OnlineOrchestrator(bus)

    # Mode manager controls active mode
    mode_manager = ModeManager(
        bus,
        offline_mode,
        online_mode,
        is_online_provider=is_online,
        scan_provider=scan,
    )

    # 1) System check/logging already initialized above

    # 2) Internet Connectivity Check
    online_now = is_online()
    bus.emit(NET_ONLINE if online_now else NET_OFFLINE, {"online": online_now})

    # 3) WiFi Network Scan (initial)
    try:
        ssids = scan()
    except Exception:
        ssids = []
    bus.emit(NET_SCAN_TICK, {"ssids": ssids})

    # 4) Connection Status already determined via online_now

    # 5) Mode Selection delegated to ModeManager
    mode_manager.start()
    
    # 6) Initialize GPIO button handler
    gpio_button = create_gpio_button_handler(bus, gpio_pin=17)
    gpio_button.start()
    
    if not gpio_button.is_available():
        logger.warning("GPIO button not available - system will run without hardware button support")

    # Background watcher for offline monitoring (ping + scan)
    stop_event = threading.Event()

    def net_watcher():
        last_online = online_now
        while not stop_event.is_set():
            now_online = is_online()
            if now_online != last_online:
                bus.emit(NET_ONLINE if now_online else NET_OFFLINE, {"online": now_online})
                last_online = now_online
            try:
                ss = scan()
            except Exception:
                ss = []
            bus.emit(NET_SCAN_TICK, {"ssids": ss})
            time.sleep(3.0)

    threading.Thread(target=net_watcher, name="net-watcher", daemon=True).start()

    def on_capture(_):
        button_logger.log_button_event("SHORT_PRESS", "Capture initiated")
        button_logger.log_capture_initiated("hardware_button")
        logger.info("Capture button pressed - handled by OfflineOrchestrator")

    def on_capture_long(_):
        button_logger.log_button_event("LONG_PRESS", "TTS language toggle")
        logger.info("Capture long - switch feedback language (placeholder)")

    def on_capture_double(_):
        button_logger.log_button_event("DOUBLE_PRESS", "Online mode requested")
        logger.info("Capture double - requesting online mode via ModeManager")
        bus.emit("MODE_ONLINE_REQUESTED", {})

    bus.subscribe(BTN_CAPTURE_SHORT, on_capture)
    bus.subscribe(BTN_CAPTURE_LONG, on_capture_long)
    bus.subscribe(BTN_CAPTURE_DOUBLE, on_capture_double)
    # Other buttons are handled inside OfflineOrchestrator already

    logger.info("System ready - waiting for events")

    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        logger.info("Shutting down system...")
        stop_event.set()
        gpio_button.stop()

if __name__ == "__main__":
    main()
