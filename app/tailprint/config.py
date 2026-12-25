import json
import secrets
import threading

from .paths import data_dir

DEFAULTS = {
    "port": 8631,
    "debug_log": False,            # write a log file for troubleshooting
    "allow_lan": False,            # also accept phones on the home Wi-Fi (private IPs)
    "default_printer": "",
    "printer_enabled": {},         # name -> bool (absent = on for real printers, off for virtual ones)
    "start_with_windows": True,
    "start_minimized": True,
    "notifications": True,
    "keep_awake": True,            # don't let the computer sleep while the server runs
    "scale": "fit",                # fit | shrink | none
}


class Config:
    def __init__(self):
        self._lock = threading.RLock()
        self.path = data_dir() / "config.json"
        self.data = dict(DEFAULTS)
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
            except Exception:
                pass
        if not self.data.get("token"):
            self.data["token"] = secrets.token_urlsafe(16)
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

    def regenerate_token(self) -> str:
        tok = secrets.token_urlsafe(16)
        self.set(token=tok)
        return tok

    def printer_enabled(self, name: str, virtual: bool) -> bool:
        return bool(self.get("printer_enabled").get(name, not virtual))
