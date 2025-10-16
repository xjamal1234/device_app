"""
ALSA-based OutputService for Raspberry Pi 4 analog audio output.

This service provides audio playback through the Raspberry Pi 4's analog headphone jack
via ALSA, supporting direct byte streaming to aplay for real-time audio output.

Hardware path: Pi 4 analog jack → PAM8403 amplifier → speaker
"""

import logging
import subprocess
import threading
import time
from typing import Optional

from app.core import events


class OutputService:
    """
    ALSA-based audio output service for Raspberry Pi 4.
    
    Provides non-blocking audio playback through the analog headphone jack
    using aplay with WAV S16_LE format at 22050 Hz sample rate.
    """
    
    def __init__(self, bus=None, alsa_device: str | None = None, sample_rate: int = 22050):
        """
        Initialize the ALSA output service.
        
        Args:
            bus: Optional EventBus for emitting AUDIO_DONE events
            alsa_device: Optional ALSA device name (auto-detected if None)
            sample_rate: Default sample rate for audio playback (default: 22050 Hz)
        """
        self.bus = bus
        self.logger = logging.getLogger("OutputService")
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._current_process: Optional[subprocess.Popen] = None
        
        # Auto-detect ALSA device if not provided
        if alsa_device is None:
            self.alsa_device = self._detect_alsa_device()
        else:
            self.alsa_device = alsa_device
            
        self.logger.info(f"OutputService initialized with ALSA device: {self.alsa_device}")
    
    def _detect_alsa_device(self) -> str:
        """
        Auto-detect the best ALSA device for analog audio output.
        
        Prefers devices containing "Headphones" or "bcm2835" (Pi analog jack).
        Falls back to "default" then "plughw:0,0" if no suitable device found.
        
        Returns:
            ALSA device name
        """
        try:
            # Try aplay -L first (list all available devices)
            result = subprocess.run(
                ["aplay", "-L"], 
                capture_output=True, 
                text=True, 
                timeout=5
            )
            
            if result.returncode == 0:
                output = result.stdout.lower()
                
                # Look for preferred devices (headphones or bcm2835)
                for line in output.split('\n'):
                    if 'headphones' in line or 'bcm2835' in line:
                        # Extract device name (usually the first word on the line)
                        device = line.split()[0] if line.split() else None
                        if device:
                            self.logger.info(f"Auto-detected ALSA device: {device}")
                            return device
            
            # Fallback: try aplay -l (list hardware devices)
            result = subprocess.run(
                ["aplay", "-l"], 
                capture_output=True, 
                text=True, 
                timeout=5
            )
            
            if result.returncode == 0:
                output = result.stdout.lower()
                for line in output.split('\n'):
                    if 'headphones' in line or 'bcm2835' in line:
                        # Extract card,device format (e.g., "plughw:0,0")
                        parts = line.split()
                        for part in parts:
                            if 'card' in part and 'device' in part:
                                device = part.replace('card', '').replace('device', '')
                                if ':' in device and ',' in device:
                                    device_name = f"plughw:{device}"
                                    self.logger.info(f"Auto-detected ALSA device: {device_name}")
                                    return device_name
                                    
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError) as e:
            self.logger.warning(f"ALSA device detection failed: {e}")
        
        # Final fallbacks
        fallback_devices = ["default", "plughw:0,0"]
        for device in fallback_devices:
            try:
                # Test if device works by running aplay with a short silence
                result = subprocess.run(
                    ["aplay", "-D", device, "-f", "S16_LE", "-r", "22050", "-t", "raw", "-d", "0.1", "/dev/zero"],
                    capture_output=True,
                    timeout=2
                )
                if result.returncode == 0:
                    self.logger.info(f"Using fallback ALSA device: {device}")
                    return device
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
                continue
        
        # Last resort
        self.logger.warning("Could not detect suitable ALSA device, using 'default'")
        return "default"
    
    def _terminate_current_process(self):
        """Safely terminate the current aplay process if running."""
        with self._lock:
            if self._current_process and self._current_process.poll() is None:
                try:
                    self._current_process.terminate()
                    # Wait briefly for graceful termination
                    try:
                        self._current_process.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        # Force kill if it doesn't terminate gracefully
                        self._current_process.kill()
                        self._current_process.wait()
                except Exception as e:
                    self.logger.warning(f"Error terminating audio process: {e}")
                finally:
                    self._current_process = None
    
    def _audio_worker(self, audio_bytes: bytes, sample_rate: int, request_id: Optional[str]):
        """
        Background worker thread for audio playback.
        
        Args:
            audio_bytes: WAV audio data to play
            sample_rate: Sample rate for playback
            request_id: Optional request ID for event emission
        """
        try:
            with self._lock:
                # Terminate any existing process
                self._terminate_current_process()
                
                # Start new aplay process
                cmd = [
                    "aplay", "-q",  # Quiet mode
                    "-D", self.alsa_device,
                    "-t", "wav",  # WAV format
                    "-"  # Read from stdin
                ]
                
                self._current_process = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                
                # Send audio data to stdin
                self._current_process.stdin.write(audio_bytes)
                self._current_process.stdin.close()
            
            # Wait for playback to complete
            return_code = self._current_process.wait()
            
            if return_code == 0:
                self.logger.debug(f"Audio playback completed successfully (request_id: {request_id})")
            else:
                self.logger.warning(f"Audio playback failed with return code {return_code} (request_id: {request_id})")
                
        except Exception as e:
            self.logger.error(f"Audio playback error: {e} (request_id: {request_id})")
        finally:
            # Clean up process reference
            with self._lock:
                self._current_process = None
            
            # Emit AUDIO_DONE event if bus is available
            if self.bus and request_id is not None:
                try:
                    self.bus.emit(events.AUDIO_DONE, {"request_id": request_id})
                except Exception as e:
                    self.logger.error(f"Failed to emit AUDIO_DONE event: {e}")
    
    def play_wav_bytes(self, audio_bytes: bytes, request_id: str | None = None) -> None:
        """
        Play WAV audio bytes through ALSA.
        
        Args:
            audio_bytes: WAV audio data (S16_LE format)
            request_id: Optional request ID for event emission
        """
        self.logger.debug(f"Starting audio playback (request_id: {request_id}, size: {len(audio_bytes)} bytes)")
        
        # Start playback in background thread
        thread = threading.Thread(
            target=self._audio_worker,
            args=(audio_bytes, self.sample_rate, request_id),
            daemon=True
        )
        thread.start()
    
    def play_bytes(self, audio_bytes: bytes, sample_rate: int | None = None, request_id: str | None = None) -> None:
        """
        Play audio bytes with optional sample rate override.
        
        Args:
            audio_bytes: Audio data (assumed to be WAV S16_LE)
            sample_rate: Optional sample rate override (defaults to instance setting)
            request_id: Optional request ID for event emission
        """
        effective_sample_rate = sample_rate if sample_rate is not None else self.sample_rate
        self.logger.debug(f"Starting audio playback with sample rate {effective_sample_rate} Hz")
        
        # Start playback in background thread with the specified sample rate
        thread = threading.Thread(
            target=self._audio_worker,
            args=(audio_bytes, effective_sample_rate, request_id),
            daemon=True
        )
        thread.start()
    
    def play_file(self, path: str, request_id: str | None = None) -> None:
        """
        Play audio file through ALSA.
        
        Args:
            path: Path to audio file
            request_id: Optional request ID for event emission
        """
        self.logger.debug(f"Starting audio file playback: {path}")
        
        def file_worker():
            try:
                with self._lock:
                    # Terminate any existing process
                    self._terminate_current_process()
                    
                    # Start aplay process for file
                    cmd = [
                        "aplay", "-q",
                        "-D", self.alsa_device,
                        path
                    ]
                    
                    self._current_process = subprocess.Popen(
                        cmd,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                
                # Wait for playback to complete
                return_code = self._current_process.wait()
                
                if return_code == 0:
                    self.logger.debug(f"Audio file playback completed: {path}")
                else:
                    self.logger.warning(f"Audio file playback failed: {path} (return code: {return_code})")
                    
            except Exception as e:
                self.logger.error(f"Audio file playback error: {path}, {e}")
            finally:
                # Clean up process reference
                with self._lock:
                    self._current_process = None
                
                # Emit AUDIO_DONE event if bus is available
                if self.bus and request_id is not None:
                    try:
                        self.bus.emit(events.AUDIO_DONE, {"request_id": request_id})
                    except Exception as e:
                        self.logger.error(f"Failed to emit AUDIO_DONE event: {e}")
        
        # Start playback in background thread
        thread = threading.Thread(target=file_worker, daemon=True)
        thread.start()
    
    def stop(self) -> None:
        """Stop current audio playback immediately."""
        self.logger.debug("Stopping audio playback")
        self._terminate_current_process()
    
    def is_playing(self) -> bool:
        """
        Check if audio is currently playing.
        
        Returns:
            True if audio is currently playing, False otherwise
        """
        with self._lock:
            return self._current_process is not None and self._current_process.poll() is None
    
    def set_alsa_device(self, device: str) -> None:
        """
        Change the ALSA device at runtime.
        
        Args:
            device: ALSA device name
        """
        self.logger.info(f"Changing ALSA device to: {device}")
        self.alsa_device = device
    
    def set_volume(self, percent: int) -> None:
        """
        Set system volume using amixer.
        
        Args:
            percent: Volume percentage (0-100)
        """
        if not (0 <= percent <= 100):
            self.logger.warning(f"Invalid volume percentage: {percent}, must be 0-100")
            return
        
        # Try different controls in order of preference
        controls = ["Headphone", "PCM", "Speaker"]
        
        for control in controls:
            try:
                result = subprocess.run(
                    ["amixer", "sset", control, f"{percent}%"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    self.logger.info(f"Set volume to {percent}% using {control} control")
                    return
                else:
                    self.logger.debug(f"Volume control {control} not available")
                    
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
                continue
        
        self.logger.warning("Could not set volume: amixer not available or no suitable controls found")
    
    def get_volume(self) -> int | None:
        """
        Get current system volume using amixer.
        
        Returns:
            Current volume percentage (0-100) or None if unable to determine
        """
        # Try different controls in order of preference
        controls = ["Headphone", "PCM", "Speaker"]
        
        for control in controls:
            try:
                result = subprocess.run(
                    ["amixer", "sget", control],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    # Parse volume percentage from amixer output
                    output = result.stdout
                    for line in output.split('\n'):
                        if '[' in line and ']' in line:
                            # Look for percentage in brackets like [50%]
                            start = line.find('[')
                            end = line.find('%', start)
                            if start != -1 and end != -1:
                                try:
                                    percent_str = line[start+1:end]
                                    percent = int(percent_str)
                                    self.logger.debug(f"Current volume: {percent}% (from {control})")
                                    return percent
                                except ValueError:
                                    continue
                    
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
                continue
        
        self.logger.warning("Could not get volume: amixer not available or no suitable controls found")
        return None

