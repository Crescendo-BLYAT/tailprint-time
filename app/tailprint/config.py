import json
import threading

from . import devices
from .paths import data_dir

DEFAULTS = {
    "port": 8631,
    "debug_log": False,            # write a log file for troubleshooting
    "allow_lan": False,            # also accept devices on the home Wi-Fi (private IPs)
    "tailscale_gateway": False,    # Tailscale runs on the gateway router (subnet router), not on this PC
    "default_printer": "",
    "printer_enabled": {},         # name -> bool (absent = on for real printers, off for virtual ones)
    "start_with_windows": True,
    "start_minimized": True,
    "notifications": True,
    "keep_awake": True,            # don't let the computer sleep while the server runs
    "scale": "fit",                # fit | shrink | none
    "flip_reverse": [],            # printers that need the back sides last sheet first (two-sided by hand)
}


class Config:
    def __init__(self):
        self._lock = threading.RLock()
        self.path = data_dir() / "config.json"
        self.data = dict(DEFAULTS)
        existed = self.path.exists()
        if existed:
            try:
                self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
            except Exception:
                pass
        # Earlier versions had one token for every device, kept here. devices.json owns it now.
        devices.start(self.data.get("token", ""))
        if self.data.pop("token", None) is not None or not existed:
            self.save()

    def get(self, key):
        with self._lock:
            return self.data.get(key, DEFAULTS.get(key))

    def set(self, **kw):
        with self._lock:
            self.data.update(kw)
            self.save()

    def save(self):
        with self._lock:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def printer_enabled(self, name: str, virtual: bool) -> bool:
        return bool(self.get("printer_enabled").get(name, not virtual))
