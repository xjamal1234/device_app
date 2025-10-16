import logging
import time
from core.bus import EventBus
from core.config import APP_NAME, KNOWN_NETWORKS
from connectivity.network_manager import NetworkManager
from session.session_store import SessionStore
from services.io.gpio_buttons import create_gpio_button_handler
from services.io.button_handler import ButtonHandler
from services.audio.tts_manager import TTSManager
from services.camera.camera import Camera
from mode.offline import OfflineMode
from mode.online import OnlineMode
from core.dependencies import Dependencies


def main():
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(APP_NAME)
    logger.info("Starting AI Reader System")

    # Initialize core components
    bus = EventBus()
    session_store = SessionStore()
    tts = TTSManager()
    camera = Camera(bus)

    network_manager = NetworkManager(bus, KNOWN_NETWORKS)

    # Create dependencies container
    deps = Dependencies(bus, tts, session_store, camera, network_manager)

    # Create mode instances
    offline_mode = OfflineMode(deps)
    online_mode = OnlineMode(deps)

    # Create button handler
    button_handler = ButtonHandler(deps)

    # Track current mode
    current_mode = None

    # Initialize GPIO button handler and pass capture handler
    gpio_button = create_gpio_button_handler(
        bus,
        gpio_pin=17,
        capture_handler=button_handler.handle_capture_press,
        long_handler=None,
        double_handler=None,
    )
    gpio_button.start()

    if not gpio_button.is_available():
        logger.warning("GPIO button not available - system will run without hardware button support")

    # Start network monitoring
    network_manager.start()

    # Determine initial mode based on network status
    if network_manager.is_online():
        current_mode = online_mode
        online_mode.start()
        button_handler.set_mode("online")
        logger.info("Starting in online mode")
    else:
        current_mode = offline_mode
        offline_mode.start()
        button_handler.set_mode("offline")
        logger.info("Starting in offline mode")

    logger.info("System ready - monitoring network status")

    try:
        # Main loop - check network status and switch modes accordingly
        while True:
            is_online = network_manager.is_online()

            # Switch modes based on network status
            if is_online and current_mode != online_mode:
                # Switch to online mode
                if current_mode and hasattr(current_mode, 'stop'):
                    current_mode.stop()
                current_mode = online_mode
                online_mode.start()
                button_handler.set_mode("online")
                logger.info("Switched to online mode")

            elif not is_online and current_mode != offline_mode:
                # Switch to offline mode
                if current_mode and hasattr(current_mode, 'stop'):
                    current_mode.stop()
                current_mode = offline_mode
                offline_mode.start()
                button_handler.set_mode("offline")
                logger.info("Switched to offline mode")

            time.sleep(3)  # Check every 3 seconds

    except KeyboardInterrupt:
        logger.info("Shutting down system...")
        if current_mode and hasattr(current_mode, 'stop'):
            current_mode.stop()
        network_manager.stop()
        gpio_button.stop()


if __name__ == "__main__":
    main()
