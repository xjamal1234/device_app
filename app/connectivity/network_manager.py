"""
Unified Network Manager - handles all network operations including QR provisioning
"""
import logging
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, List

from services.vision import qr_detector as qr_checker
from connectivity.qr_provisionong import parse_wifi_qr, WiFiCredentials
from core import events as E

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class NmcliResult:
    ok: bool
    rc: int
    out: str
    err: str

class NetworkManager:
    """Unified network management with QR provisioning capabilities"""
    
    def __init__(self, bus, known_networks: dict = None):
        self.bus = bus
        self.known_networks = known_networks or {}
        self._stop_event = threading.Event()
        self._watcher_thread = None
        self._is_online = False
        
    def start(self):
        """Start network monitoring"""
        if self._watcher_thread is None:
            self._watcher_thread = threading.Thread(
                target=self._network_watcher, 
                name="network-watcher", 
                daemon=True
            )
            self._watcher_thread.start()
            
    def stop(self):
        """Stop network monitoring"""
        self._stop_event.set()
        if self._watcher_thread:
            self._watcher_thread.join(timeout=2.0)
            
    def is_online(self, host: str = "8.8.8.8", count: int = 1, timeout_s: float = 1.0) -> bool:
        """Check internet connectivity"""
        try:
            import platform
            if platform.system().lower().startswith("win"):
                cmd = ["ping", "-n", str(count), "-w", str(int(timeout_s*1000)), host]
            else:
                cmd = ["ping", "-c", str(count), "-W", str(int(timeout_s)), host]
            
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                  text=True, timeout=timeout_s+0.5)
            return result.returncode == 0
        except Exception as e:
            logger.warning("ping failed: %s", repr(e))
            return False
            
    def scan_networks(self) -> List[str]:
        """Scan for available WiFi networks"""
        try:
            result = subprocess.run(
                ["nmcli", "-t", "-f", "SSID", "dev", "wifi", "list"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10
            )
            if result.returncode != 0:
                return []
                
            ssids = []
            for line in result.stdout.splitlines():
                ssid = (line or "").strip()
                if ssid and ssid not in ssids:
                    ssids.append(ssid)
            return ssids
        except Exception as e:
            logger.warning("Network scan failed: %s", e)
            return []
            
    def get_active_ssid(self) -> Optional[str]:
        """Get currently connected WiFi SSID"""
        try:
            result = subprocess.run(
                ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5
            )
            if result.returncode != 0:
                return None
                
            for line in result.stdout.splitlines():
                parts = line.split(":")
                if len(parts) >= 2 and parts[0] == "yes":
                    return parts[1] or None
            return None
        except Exception as e:
            logger.warning("Get active SSID failed: %s", e)
            return None
            
    def connect_to_network(self, ssid: str, password: Optional[str] = None, 
                          hidden: bool = False) -> bool:
        """Connect to a WiFi network"""
        try:
            cmd = ["nmcli", "dev", "wifi", "connect", ssid]
            if password:
                cmd.extend(["password", password])
            if hidden:
                cmd.extend(["hidden", "yes"])
                
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                  text=True, timeout=20)
            
            if result.returncode == 0:
                # Verify connection
                deadline = time.time() + 8.0
                while time.time() < deadline:
                    if self.is_online():
                        return True
                    time.sleep(0.6)
            return False
        except Exception as e:
            logger.warning("Network connection failed: %s", e)
            return False
            
    def handle_qr_frame(self, image_rgb: Any) -> qr_checker.QRDecision:
        """Process QR code from captured frame"""
        decision = qr_checker.classify_frame(image_rgb)
        
        if decision.kind == "wifi_qr":
            creds = decision.creds
            ssid = getattr(creds, "ssid", None)
            password = getattr(creds, "password", None)
            hidden = bool(getattr(creds, "hidden", False))
            
            if ssid:
                logger.info("Connecting to QR network: %s", ssid)
                success = self.connect_to_network(ssid, password, hidden)
                if success:
                    self.bus.emit(E.NET_ONLINE, {"online": True, "ssid": ssid})
                else:
                    self.bus.emit(E.NET_CONNECT_FAILED, {"ssid": ssid})
                    
        return decision
        
    def attempt_auto_connect(self, ssids: List[str]) -> bool:
        """Try to connect to known networks from scan results"""
        for ssid in ssids:
            if ssid in self.known_networks:
                creds = self.known_networks[ssid]
                password = creds.get("password")
                security = creds.get("security")
                
                logger.info("Attempting auto-connect to: %s", ssid)
                self.bus.emit(E.NET_CONNECTING, {"ssid": ssid})
                
                success = self.connect_to_network(ssid, password)
                if success:
                    self.bus.emit(E.NET_ONLINE, {"online": True, "ssid": ssid})
                    return True
                else:
                    self.bus.emit(E.NET_CONNECT_FAILED, {"ssid": ssid})
                    
        return False
        
    def _network_watcher(self):
        """Background network monitoring thread"""
        last_online = self.is_online()
        self._is_online = last_online
        self.bus.emit(E.NET_ONLINE if last_online else E.NET_OFFLINE, {"online": last_online})
        
        while not self._stop_event.is_set():
            try:
                # Check connectivity
                now_online = self.is_online()
                if now_online != last_online:
                    self._is_online = now_online
                    self.bus.emit(E.NET_ONLINE if now_online else E.NET_OFFLINE, {"online": now_online})
                    last_online = now_online
                    
                # Scan networks
                ssids = self.scan_networks()
                self.bus.emit(E.NET_SCAN_TICK, {"ssids": ssids})
                
                # Auto-connect if offline and known networks available
                if not now_online and self.known_networks:
                    self.attempt_auto_connect(ssids)
                    
            except Exception as e:
                logger.warning("Network watcher error: %s", e)
                
            time.sleep(3.0)
