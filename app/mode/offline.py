
from typing import List, Optional
from services.camera.camera import Camera
from connectivity.network import handle_frame
from services.vision.qr_detector import classify_frame
from services.vision.ocr import run_ocr_placeholder
from core import events as E
from core import config as C
from connectivity import network
import time

class OfflineOrchestrator:
    """
    Offline بسيط: يلتقط → يستقبل OCR_DONE(lines) → يقرأ السطر الحالي
    يفترض وجود:
      - bus: EventBus بنمطك الحالي (subscribe/emit)
      - tts: كائن يوفر speak(text) و stop()
      - session_store: يوفر save_state(dict) و load_state(default)
    """
    def __init__(self, bus, tts, session_store, camera: Optional[Camera] = None):
        self.bus = bus
        self.tts = tts
        self.session_store = session_store
        self.camera = camera

        self.lines: List[str] = []
        self.line_index: int = 0
        self.paused: bool = False
        self._started: bool = False
        self.busy_with_capture: bool = False

    def name(self) -> str:
        return "offline"

    # ---------- lifecycle ----------
    def start(self):
        if self._started:
            return
        self._started = True

        # استرجاع آخر حالة
        state = self.session_store.load_state(default={"lineIndex": 0})
        self.line_index = int(state.get("lineIndex", 0))

        # اشتراكات للأزرار/الـOCR
        self.bus.subscribe(E.BTN_CAPTURE_SHORT, self._on_capture)
        self.bus.subscribe(E.BTN_NEXT_SHORT, self._on_next)
        self.bus.subscribe(E.BTN_PREV_SHORT, self._on_prev)
        self.bus.subscribe(E.BTN_NEXT_LONG, self._on_resume)
        self.bus.subscribe(E.BTN_PREV_LONG, self._on_pause)

        self.bus.subscribe(E.OCR_DONE, self._on_ocr_done)
        self.bus.subscribe(E.OCR_EMPTY, self._on_ocr_empty)

        # Autoconnect subscriptions
        self.bus.subscribe(E.NET_OFFLINE, self._on_net_offline)
        self.bus.subscribe(E.NET_SCAN_TICK, self._on_scan_tick)
        self.bus.subscribe(E.NET_ONLINE, self._on_net_online)
        self.bus.subscribe(E.NET_CONNECT_FAILED, self._on_connect_failed)

        # Announce offline mode on entry
        try:
            self.tts.speak("Offline")
        except Exception:
            pass

    def stop(self):
        # تنظيف بسيط (اختياري)
        self._started = False
        try:
            self.tts.stop()
        except Exception:
            pass

    # ---------- events ----------
    def _on_capture(self, _data=None):
        if self.paused:
            return
        if self.camera is None:
            return
        self.busy_with_capture = True
        
        # Optional delay before capturing (configured via CAPTURE_DELAY_S)
        try:
            delay_s = float(getattr(C, "CAPTURE_DELAY_S", 0.0))
        except Exception:
            delay_s = 0.0
        if delay_s > 0:
            time.sleep(delay_s)

        try:
            frame = self.camera.capture()
            if frame is None:
                self.busy_with_capture = False
                return
                
            # Optionally classify for QR first
            decision = None
            if getattr(C, "CAPTURE_QR_ENABLED", True):
                try:
                    decision = classify_frame(frame)
                except Exception as e:
                    print(f"[Offline] QR classify failed: {e}")
                    decision = None
                
            if decision and getattr(decision, "kind", "") == "wifi_qr":
                print(f"[Offline] QR detected: {decision.kind}")
                try:
                    result = handle_frame(frame)
                    print(f"[Offline] QR handled via network; result: {result}")
                except Exception as e:
                    print(f"[Offline] QR handling failed: {e}")
                finally:
                    self.busy_with_capture = False
                return
            else:
                # fallback to OCR placeholder
                lines = run_ocr_placeholder(frame)
                print(f"[Offline] OCR produced {len(lines)} lines")
                self.bus.emit("OCR_DONE", {"lines": lines})
                self.busy_with_capture = False
                
        except Exception as e:
            print(f"[Offline] Capture error: {e}")
            self.busy_with_capture = False

    def _on_ocr_done(self, data):
        # توقع data: {"lines": List[str]}
        lines = (data or {}).get("lines") or []
        if not lines:
            return
        self.lines = lines
        self.line_index = min(self.line_index, len(self.lines) - 1) if self.lines else 0
        self._read_current_line()
        self._save_state()
        self.busy_with_capture = False

    def _on_ocr_empty(self, _data=None):
        # self._speak("ما في نص مقروء")
        self.busy_with_capture = False
        pass

    # ---------- autoconnect handlers ----------
    def _on_net_offline(self, _data=None):
        # remain in offline; watcher in main handles emits
        pass

    def _on_scan_tick(self, data):
        if self.busy_with_capture:
            return
        ssids = (data or {}).get("ssids") or []
        known = self.session_store.get_known_networks() or C.KNOWN_NETWORKS
        if not known:
            return
        # try a single candidate per tick subject to backoff
        for ssid in ssids:
            creds = known.get(ssid)
            if not creds:
                continue
            if self.session_store.last_attempt_age(ssid) < float(C.AUTOCONNECT_BACKOFF_S):
                continue
            self.session_store.mark_connect_attempt(ssid)
            try:
                self.tts.speak(f"Connecting to {ssid}")
            except Exception:
                pass
            network.attempt_connect(self.bus, ssid, creds.get("password"), creds.get("security"))
            break

    def _on_net_online(self, _data=None):
        try:
            self.tts.speak("Online")
        except Exception:
            pass
        # Ask manager to switch
        self.bus.emit(E.MODE_ONLINE_REQUESTED, {})

    def _on_connect_failed(self, data=None):
        try:
            self.tts.speak("Connection failed")
        except Exception:
            pass

    def _on_next(self, _data=None):
        if not self.lines or self.paused:
            return
        if self.line_index < len(self.lines) - 1:
            self.line_index += 1
            self._read_current_line()
            self._save_state()

    def _on_prev(self, _data=None):
        if not self.lines or self.paused:
            return
        if self.line_index > 0:
            self.line_index -= 1
            self._read_current_line()
            self._save_state()

    def _on_pause(self, _data=None):
        self.paused = True
        try:
            self.tts.stop()
        except Exception:
            pass
        # self._speak("توقفت القراءة")

    def _on_resume(self, _data=None):
        self.paused = False
        # self._speak("استئناف")
        self._read_current_line()

    # ---------- helpers ----------
    def _read_current_line(self):
        if not self.lines or self.paused:
            return
        line = self.lines[self.line_index]
        try:
            self.tts.speak(line)
        except Exception as e:
            print("[Offline] TTS error:", e)

    def _save_state(self):
        try:
            self.session_store.save_state({"mode": "Offline", "lineIndex": self.line_index})
        except Exception:
            pass

