# mode/mode_manager.py
from typing import Callable, Optional
import threading, time

class ModeManager:


    def __init__(self, bus, offline_mode, online_mode=None,
                 is_online_provider: Callable[[], bool] = lambda: False,
                 scan_provider: Optional[Callable[[], list]] = None):
        self.bus = bus
        self.offline = offline_mode
        self.online = online_mode
        self.is_online_provider = is_online_provider
        self.scan_provider = scan_provider
        self._active = None  # offline/online
        self._watcher_stop: Optional[threading.Event] = None

        # اسمع تغيّر الشبكة من الـBus (يوافق main.py عندك)
        try:
            # Legacy NET_STATUS not used; listen to new events
            self.bus.subscribe("MODE_ONLINE_REQUESTED", self._on_mode_online_requested)
            self.bus.subscribe("NET_OFFLINE", self._on_net_offline)
            self.bus.subscribe("NET_ONLINE", self._on_net_online)
        except Exception as e:
            # لو بدك تشغّله بدون Bus بوضع تجريبي
            print("[ModeManager] WARN: no bus subscribe:", e)

    # -------- lifecycle --------
    def start(self):
        online_now = False
        try:
            online_now = bool(self.is_online_provider())
        except Exception:
            pass

        if online_now and self.online is not None:
            self._switch(self.online)
        else:
            self._switch(self.offline)

        # start background network watcher if providers available
        if self._watcher_stop is None:
            self._watcher_stop = threading.Event()
            def _watch():
                last_online = online_now
                while not self._watcher_stop.is_set():
                    try:
                        now_online = bool(self.is_online_provider())
                    except Exception:
                        now_online = False
                    if now_online != last_online:
                        self.bus.emit("NET_ONLINE" if now_online else "NET_OFFLINE", {"online": now_online})
                        last_online = now_online
                    if self.scan_provider is not None:
                        try:
                            ss = self.scan_provider() or []
                        except Exception:
                            ss = []
                        self.bus.emit("NET_SCAN_TICK", {"ssids": ss})
                    time.sleep(3.0)
            threading.Thread(target=_watch, name="mode-net-watcher", daemon=True).start()

    def stop(self):
        if self._watcher_stop is not None:
            self._watcher_stop.set()
            self._watcher_stop = None

    # -------- event handler --------
    def _on_mode_online_requested(self, _data=None):
        try:
            if bool(self.is_online_provider()):
                self.switch_to_online()
        except Exception:
            pass

    def _on_net_offline(self, _data=None):
        # Explicitly switch to offline on disconnect
        self.switch_to_offline()

    def _on_net_online(self, _data=None):
        # If online available, ensure we are in online mode when requested elsewhere
        try:
            if bool(self.is_online_provider()):
                self.switch_to_online()
        except Exception:
            pass

    # -------- switching --------
    def _switch(self, target):
        if target is None:
            print("[ModeManager] target mode is None (ignored).")
            return
        if self._active is target:
            # لا تعيد تشغيل نفس الوضع بلا داعي
            return

        # أوقف الوضع السابق إن أمكن
        if self._active and hasattr(self._active, "stop"):
            try:
                self._active.stop()
            except Exception as e:
                print("[ModeManager] stop() error:", e)

        self._active = target
        if hasattr(self._active, "start"):
            self._active.start()

    def switch_to_offline(self):
        self._switch(self.offline)

    def switch_to_online(self):
        if self.online is None:
            print("[ModeManager] online mode not provided (placeholder).")
            return
        self._switch(self.online)

    def current(self) -> str:
        return self._active.name() if self._active else "none"

