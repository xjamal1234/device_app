import numpy as np
import logging
import time
from datetime import datetime
from pathlib import Path
from core import config as C


class Camera:
    def __init__(self, bus):
        self.bus = bus
        self.logger = logging.getLogger(__name__)
        self._warm = False
        self._use_picam2 = False
        self._picam2 = None

        # Try PiCamera2 first
        try:
            from picamera2 import Picamera2  # type: ignore
            self._picam2 = Picamera2()
            # Prefer a still high-res configuration if width/height are provided
            still_size = None
            if int(getattr(C, "CAMERA_STILL_WIDTH", 0)) > 0 and int(getattr(C, "CAMERA_STILL_HEIGHT", 0)) > 0:
                still_size = {
                    "size": (int(getattr(C, "CAMERA_STILL_WIDTH", 0)), int(getattr(C, "CAMERA_STILL_HEIGHT", 0))),
                    "format": "RGB888",
                }
            if still_size is not None:
                self._picam2.configure(self._picam2.create_still_configuration(main=still_size))
            else:
                # fallback to preview configuration
                self._picam2.configure(self._picam2.create_preview_configuration(main={"format": "RGB888"}))
            self._use_picam2 = True
        except Exception:
            self._use_picam2 = False

    def _ensure_started(self):
        if not self._warm and self._use_picam2 and self._picam2 is not None:
            self._picam2.start()
            self._warm = True

    def capture(self):
        self._ensure_started()

        if self._use_picam2 and self._picam2 is not None:
            # Warm-up to improve exposure/focus and avoid black frames
            try:
                time.sleep(float(getattr(C, "CAMERA_WARMUP_S", 0.4)))
                _ = self._picam2.capture_array()  # discard first warm frame
            except Exception:
                pass
            frame = self._picam2.capture_array()
            # Stop immediately after single capture
            try:
                self._picam2.stop()
            finally:
                self._warm = False
            # Optional save
            if C.CAPTURE_SAVE_ENABLED:
                try:
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    out_base = Path(C.CAPTURE_SAVE_DIR) / f"capture_{ts}"
                    # Prefer JPEG if Pillow available
                    try:
                        from PIL import Image  # type: ignore
                        img_path = out_base.with_suffix('.jpg')
                        Image.fromarray(frame).save(img_path)
                        self.logger.info(f"Saved capture: {img_path}")
                    except Exception:
                        npy_path = out_base.with_suffix('.npy')
                        np.save(npy_path, frame)
                        self.logger.info(f"Saved capture: {npy_path}")
                except Exception as e:
                    self.logger.error(f"Failed to save capture: {e}")
            try:
                self.logger.info(f"Captured frame shape={getattr(frame, 'shape', None)} dtype={getattr(frame, 'dtype', None)}")
            except Exception:
                pass
            self.bus.emit("CAMERA_SHOT_OK")
            return frame

        # Fallback: return a dummy black frame
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        if C.CAPTURE_SAVE_ENABLED:
            try:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_base = Path(C.CAPTURE_SAVE_DIR) / f"capture_{ts}"
                try:
                    from PIL import Image  # type: ignore
                    img_path = out_base.with_suffix('.jpg')
                    Image.fromarray(frame).save(img_path)
                    self.logger.info(f"Saved capture: {img_path}")
                except Exception:
                    npy_path = out_base.with_suffix('.npy')
                    np.save(npy_path, frame)
                    self.logger.info(f"Saved capture: {npy_path}")
            except Exception as e:
                self.logger.error(f"Failed to save capture: {e}")
        try:
            self.logger.info(f"Captured frame shape={getattr(frame, 'shape', None)} dtype={getattr(frame, 'dtype', None)}")
        except Exception:
            pass
        self.bus.emit("CAMERA_SHOT_OK")
        return frame
