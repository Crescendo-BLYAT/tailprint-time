"""Guest passes: let a visitor print without giving them your server's token.

A pass has its own secret, stops working after a set time or number of prints, and can only reach one
printer. It is kept in guests.json, which is read again on every request, so a pass made or revoked
from the command line applies at once to a running server."""
import ipaddress
import json
import os
import secrets
import threading
import time
from dataclasses import asdict, dataclass

from .paths import data_dir

MAX_COPIES = 5
MAX_BYTES = 25 * 1024 * 1024
# No Office formats: opening a stranger's document in Word or Excel could run its macros.
TYPES = (".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".txt")

_lock = threading.RLock()
_PICTURES = {"PNG", "JPEG", "MPO", "BMP", "GIF", "TIFF", "WEBP"}
MAX_FAILS, FAIL_WINDOW = 20, 300     # wrong tokens from one address before it has to wait


@dataclass
class Pass:
    id: str
    name: str
    token: str
    expires: float
    jobs_left: int
    printer: str = ""      # "" = the server's default printer
    lan: bool = False      # may connect over home Wi-Fi, not only Tailscale

    @property
    def live(self) -> bool:
        return self.jobs_left > 0 and time.time() < self.expires

    def time_left(self) -> str:
        m = max(0, int((self.expires - time.time()) / 60))
        if m >= 48 * 60:
            return f"{m // (24 * 60)} days"
        return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def _path():
    return data_dir() / "guests.json"


def _load() -> list:
    try:
        return [Pass(**d) for d in json.loads(_path().read_text(encoding="utf-8"))]
    except Exception:  # missing or damaged: no guests, never "everyone"
        return []


def _save(passes):
    tmp = _path().with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump([asdict(p) for p in passes], f)
    os.replace(tmp, _path())


def active() -> list:
    with _lock:
        return [p for p in _load() if p.live]


def create(name="Guest", hours=4.0, jobs=10, printer="", lan=False) -> Pass:
    hours = min(max(float(hours), 1 / 60), 24 * 30)
    p = Pass(secrets.token_hex(3), (name or "Guest").strip()[:40] or "Guest", secrets.token_urlsafe(16),
             time.time() + hours * 3600, min(max(int(jobs), 1), 500), printer, bool(lan))
    with _lock:
        _save([x for x in _load() if x.live] + [p])
    return p


def revoke(key: str) -> bool:
    """By id or name."""
    with _lock:
        passes = _load()
        keep = [p for p in passes if key not in (p.id, p.name)]
        _save(keep)
        return len(keep) != len(passes)


def find(token: str):
    if not token:
        return None
    return next((p for p in active() if secrets.compare_digest(token.encode(), p.token.encode())), None)


def change_jobs(pass_id: str, by: int) -> bool:
    """Take (-1) or give back (+1) one print. False if there was none left to take."""
    with _lock:
        passes = _load()
        for p in passes:
            if p.id == pass_id:
                if by < 0 and not p.live:
                    return False
                p.jobs_left += by
                _save(passes)
                return True
        return False


def lan_open() -> bool:
    return any(p.lan for p in active())


def content_matches(f, ext: str) -> bool:
    """Is the file really what its name says? The print system goes by content, so a guest's
    "photo.png" must not turn out to be PostScript or a document."""
    try:
        f.seek(0)
        head = f.read(1024)
        if ext == ".pdf":
            return head.startswith(b"%PDF-")
        if ext == ".txt":
            f.seek(0)
            return not head.startswith((b"%!", b"%PDF", b"\x1b", b"\x04")) and b"\0" not in f.read()
        from PIL import Image
        f.seek(0)
        with Image.open(f) as picture:
            return picture.format in _PICTURES
    except Exception:
        return False
    finally:
        f.seek(0)


class Throttle:
    """Slows down anyone trying tokens until one fits."""

    def __init__(self):
        self._lock = threading.Lock()
        self._fails = {}

    def _recent(self, host):
        cutoff = time.time() - FAIL_WINDOW
        return [t for t in self._fails.get(host, ()) if t > cutoff]

    def blocked(self, host) -> bool:
        with self._lock:
            return len(self._recent(host)) >= MAX_FAILS

    def fail(self, host):
        with self._lock:
            if len(self._fails) > 1000:
                self._fails.clear()
            self._fails[host] = self._recent(host) + [time.time()]


def is_home_network(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_private
