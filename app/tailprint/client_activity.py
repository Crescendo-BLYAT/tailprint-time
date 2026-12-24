"""Small shared log of what the client / virtual-printer helper did (shown on the Activity page)."""
import json
from datetime import datetime

from .paths import data_dir


class ActivityLog:
    def __init__(self):
        self.path = data_dir() / "client_activity.json"

    def _load(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def add(self, text: str, ok: bool = True):
        items = self._load()
        items.append({"t": datetime.now().strftime("%d %b %H:%M:%S"), "ok": ok, "text": text})
        try:
            self.path.write_text(json.dumps(items[-150:]), encoding="utf-8")
        except OSError:
            pass

    def recent(self) -> list:
        return list(reversed(self._load()))

    def stamp(self) -> int:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return 0
