import json
import threading
from collections import deque
from dataclasses import asdict, dataclass

from .paths import data_dir


@dataclass
class Job:
    time: str
    file: str
    printer: str
    copies: int
    ok: bool
    message: str = ""
    client: str = ""
    kind: str = ""          # "held": waiting for its sender at the printer


class JobLog:
    def __init__(self, maxlen=200):
        self._lock = threading.Lock()
        self._path = data_dir() / "jobs.json"
        self._items = deque(maxlen=maxlen)
        self.version = 0
        try:
            for d in json.loads(self._path.read_text(encoding="utf-8")):
                self._items.append(Job(**d))
        except Exception:
            pass

    def add(self, job: Job):
        with self._lock:
            self._items.append(job)
            self.version += 1
            try:
                self._path.write_text(json.dumps([asdict(j) for j in self._items]), encoding="utf-8")
            except Exception:
                pass

    def recent(self):
        with self._lock:
            return list(reversed(self._items))
