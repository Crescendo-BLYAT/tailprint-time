"""Paired devices: each one gets its own token, so any of them can be removed without touching the rest.

The pairing code on screen holds a token nobody has used yet. The first device that connects with it keeps
it, and the server makes a new one for the next code. Installs from before this existed had one token for
everything; that "old shared token" keeps working until it is turned off.

Everything is kept in devices.json, which is read again on every request (like guests.json), so removing a
device from the command line applies at once to a running server."""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass

from .paths import data_dir

SEEN_EVERY = 60      # seconds between "last used" updates
MAX_SHARED = 100     # rows kept for devices on the old shared token

_lock = threading.RLock()


@dataclass
class Device:
    id: str
    token: str          # "" = uses the old shared token
    kind: str
    address: str
    added: float
    seen: float

    @property
    def shared(self) -> bool:
        return not self.token


@contextmanager
def _locked():
    """One reader or writer at a time, also across programs (server window and command line)."""
    with _lock, open(data_dir() / "devices.lock", "a+") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            yield                       # closing the file releases it


def _path():
    return data_dir() / "devices.json"


def _new_token():
    return secrets.token_urlsafe(16)


def _save(state):
    tmp = _path().with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({**state, "devices": [asdict(d) for d in state["devices"]]}, f)
    os.replace(tmp, _path())


def _load(shared="") -> dict:
    """The caller holds the lock. `shared` only matters the first time, when there's no file yet."""
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return {"shared": str(data["shared"]), "next": str(data["next"]) or _new_token(),
                "devices": [Device(**d) for d in data["devices"]]}
    except FileNotFoundError:
        state = {"shared": shared, "next": _new_token(), "devices": []}
    except (ValueError, KeyError, TypeError):   # damaged: nobody gets in until they pair again
        state = {"shared": "", "next": _new_token(), "devices": []}
    _save(state)
    return state


def start(old_token: str = ""):
    """Creates devices.json. `old_token` is the single token of an earlier version, which stays valid."""
    with _locked():
        _load(old_token)


def pairing_token() -> str:
    """The token for the pairing code shown right now."""
    with _locked():
        return _load()["next"]


def shared_on() -> bool:
    with _locked():
        return bool(_load()["shared"])


def devices() -> list:
    """Most recently used first."""
    with _locked():
        return sorted(_load()["devices"], key=lambda d: -d.seen)


def _same(a: str, b: str) -> bool:
    return bool(b) and secrets.compare_digest(a.encode(), b.encode())


def valid(token: str) -> bool:
    """Is this one of the owner's tokens?"""
    if not token:
        return False
    with _locked():
        s = _load()
    return any(_same(token, t) for t in [s["next"], s["shared"], *(d.token for d in s["devices"])])


def token_id(token: str) -> str:
    """Names a token without giving it away."""
    return hashlib.sha256(f"tailprint-id:{token}".encode()).hexdigest()[:16]


def proof(token: str, nonce: str) -> str:
    return hmac.new(token.encode(), f"tailprint-prove:{nonce}".encode(), hashlib.sha256).hexdigest()


def prove(ident: str, nonce: str) -> str:
    """Shows that this server holds the token named `ident`, so that a device only sends its token to a
    local address that really is its server. "" if no device has that token."""
    with _locked():
        s = _load()
    for t in [s["next"], s["shared"], *(d.token for d in s["devices"])]:
        if t and _same(ident, token_id(t)):
            return proof(t, nonce)
    return ""


def kind_of(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if ua.startswith("okhttp"):
        return "Android app"
    if "cfnetwork" in ua:
        return "iPhone or iPad app"
    if ua.startswith("mozilla"):
        return "Web browser"
    if ua.startswith(("python-requests", "python-urllib")):
        return "Computer"
    return "App"


def seen(token: str, address: str, user_agent: str):
    """Called for every request the server accepts from the owner: notes who it was. A device using the
    pairing code for the first time is added here, and the code moves on."""
    now, kind = time.time(), kind_of(user_agent)
    with _locked():
        s = _load()
        rows = s["devices"]

        def add(own_token):
            rows.append(Device(secrets.token_hex(3), own_token, kind, address, now, now))

        if _same(token, s["next"]):
            # a device that pairs again no longer counts as one still on the old token
            rows[:] = [d for d in rows if not (d.shared and d.address == address and d.kind == kind)]
            add(token)
            s["next"] = _new_token()
            _save(s)
            return
        if _same(token, s["shared"]):
            row = next((d for d in rows if d.shared and d.address == address and d.kind == kind), None)
            if row is None:
                add("")
                old = sorted((d for d in rows if d.shared), key=lambda d: d.seen)
                for d in old[:-MAX_SHARED]:
                    rows.remove(d)
                _save(s)
                return
        else:
            row = next((d for d in rows if _same(token, d.token)), None)
        if row and (now - row.seen >= SEEN_EVERY or row.address != address):
            row.address, row.seen = address, now
            if kind != "App":
                row.kind = kind
            _save(s)


def remove(device_id: str) -> bool:
    """Ends one device's access. Not for devices on the old shared token: they can only go together
    (turn_off_shared), because they all hold the same secret."""
    with _locked():
        s = _load()
        keep = [d for d in s["devices"] if d.id != device_id or d.shared]
        if len(keep) == len(s["devices"]):
            return False
        s["devices"] = keep
        _save(s)
        return True


def turn_off_shared():
    """Ends the old token, for every device that has it. A new pairing code too, to be sure."""
    with _locked():
        s = _load()
        s.update(shared="", next=_new_token(), devices=[d for d in s["devices"] if not d.shared])
        _save(s)


def remove_all():
    with _locked():
        _load()
        _save({"shared": "", "next": _new_token(), "devices": []})


def when(stamp: float) -> str:
    then, today = time.localtime(stamp), time.localtime()
    if then[:3] == today[:3]:
        return time.strftime("today %H:%M", then)
    return time.strftime("%d %b %Y" if then.tm_year != today.tm_year else "%d %b %H:%M", then)


def describe(d: Device, names: dict):
    """-> (name, detail lines) for the list. `names` maps Tailscale addresses to computer names."""
    address = d.address.removeprefix("::ffff:")
    name = "This computer" if address in ("127.0.0.1", "::1") else names.get(address) or address
    added = f"Added {when(d.added)}" + (f"  ·  {address}" if name != address else "")
    return name, [f"Last used {when(d.seen)}", added]
