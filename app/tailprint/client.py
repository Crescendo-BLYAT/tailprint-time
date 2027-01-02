"""TailPrint Time client core: talk to a TailPrint Time server (Windows app, Linux/Pi server, or the same API)."""
import json
import mimetypes
import secrets
import socket
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

from . import __version__, devices, netutil, updates
from .paths import data_dir
from .util import clip

SUPPORTED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".txt",
                 ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf"}


class ClientError(Exception):
    pass


class Unreachable(ClientError):
    """No answer from the server. `maybe_sent`: it may have received the request all the same."""

    def __init__(self, text: str, maybe_sent: bool = False):
        super().__init__(text)
        self.maybe_sent = maybe_sent


@dataclass
class Server:
    name: str
    url: str
    token: str
    local: str = ""     # "ip:port" on the local network, for when Tailscale or the internet is down

    @property
    def base(self) -> str:
        return _base(self.url)


def _base(address: str) -> str:
    u = address.strip().rstrip("/")
    return u if not u or u.startswith(("http://", "https://")) else f"http://{u}"


def parse_pair_link(text: str) -> Server:
    """tailprint://pair?name=..&url=host:port&token=..  (from the server's Status tab / `info`)."""
    u = urllib.parse.urlparse(text.strip())
    q = urllib.parse.parse_qs(u.query)
    if u.scheme != "tailprint" or "url" not in q or "token" not in q:
        raise ClientError("That isn't a TailPrint pairing link")
    return Server((q.get("name") or ["Server"])[0], q["url"][0], q["token"][0],
                  (q.get("local") or [""])[0])


class ClientConfig:
    def __init__(self):
        self.path = data_dir() / "client.json"
        self.data = {"servers": [], "default": "", "last_server": "", "last_printer": {}, "agent_auto": True, "prefs": {}, "debug_log": False,
                     "sheets_saved": 0}
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except Exception:
            pass

    def save(self):
        try:  # the count only goes up, and the window and the tray helper both save
            stored = json.loads(self.path.read_text(encoding="utf-8")).get("sheets_saved", 0)
            self.data["sheets_saved"] = max(int(stored), int(self.data.get("sheets_saved") or 0))
        except Exception:
            pass
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    PREF_DEFAULTS = {"server": "", "printer": "", "copies": 1, "duplex": "", "mono": False, "paper": "", "orientation": "",
                     "nup": 1, "skip_blank": False}

    def prefs(self) -> dict:
        """Default server/printer/options used for jobs that are sent without asking."""
        return {**self.PREF_DEFAULTS, **(self.data.get("prefs") or {})}

    def set_prefs(self, **kw):
        self.data["prefs"] = {**self.prefs(), **kw}
        self.save()

    def add_saved(self, sheets: int):
        self.data["sheets_saved"] = int(self.data.get("sheets_saved") or 0) + int(sheets)
        self.save()

    def servers(self) -> list:
        return [Server(**s) for s in self.data["servers"]]

    def add(self, server: Server):
        items = [s for s in self.data["servers"] if s["name"].lower() != server.name.lower()]
        items.append(asdict(server))
        self.data["servers"] = items
        if not self.data["default"]:
            self.data["default"] = server.name
        self.save()

    def remove(self, name: str):
        self.data["servers"] = [s for s in self.data["servers"] if s["name"].lower() != name.lower()]
        if self.data["default"].lower() == name.lower():
            self.data["default"] = self.data["servers"][0]["name"] if self.data["servers"] else ""
        self.save()

    def set_local(self, server: Server):
        """Remembers a saved server's new local address."""
        for s in self.data["servers"]:
            if s["url"] == server.url and s["token"] == server.token and s.get("local", "") != server.local:
                s["local"] = server.local
                self.save()

    def set_default(self, name: str):
        self.data["default"] = name
        self.save()

    def find(self, name=None) -> Server:
        servers = self.servers()
        if not servers:
            raise ClientError("No servers yet. Add one with: tailprint-time pair \"tailprint://pair?...\"")
        if name:
            for s in servers:
                if name.lower() in (s.name.lower(), s.url.lower()):
                    return s
            raise ClientError(f"Unknown server '{name}'. Known: {', '.join(s.name for s in servers)}")
        for s in servers:
            if s.name.lower() == self.data["default"].lower():
                return s
        return servers[0]


def _error_text(r: requests.Response) -> str:
    if r.status_code == 401:
        return "Wrong token"
    if r.status_code == 403:
        return "The server refused this computer (connect through Tailscale, or enable 'home Wi-Fi' or 'Tailscale is on my router' on the server)"
    try:
        return r.json().get("detail") or f"HTTP {r.status_code}"
    except Exception:
        return r.text.strip()[:200] or f"HTTP {r.status_code}"


def _never_sent(e: requests.ConnectionError) -> bool:
    """True if the connection was never made, so nothing can have reached the server."""
    return any(w in str(e) for w in ("NewConnectionError", "NameResolutionError", "Connection refused",
                                     "ConnectTimeoutError", "Failed to establish a new connection"))


def _answers(base: str) -> bool:
    u = urllib.parse.urlparse(base)
    try:
        socket.create_connection((u.hostname, u.port or 80), timeout=4).close()
        return True
    except (OSError, ValueError):
        return False


def _is_lan_base(base: str) -> bool:
    u = urllib.parse.urlparse(base)
    return netutil.is_lan_ip(u.hostname or "")


def _check_local(server: Server, base: str):
    """The local address is plain HTTP and, on another network, may belong to a stranger. So whoever is
    there has to show it already holds our token before we send it."""
    name, nonce = clip(server.name), secrets.token_hex(16)
    try:
        r = requests.get(base + "/prove", params={"id": devices.token_id(server.token), "nonce": nonce},
                         timeout=(4, 10), allow_redirects=False)
    except requests.RequestException:
        raise Unreachable(f"Can't reach {name} through Tailscale or on the local network. Is the server running?")
    if r.status_code == 403:
        raise Unreachable(f"{name} is on this network but refuses local devices. Turn on 'home Wi-Fi' or "
                          "'Tailscale is on my router' in the server's Settings")
    if r.status_code == 401:
        raise Unreachable("Wrong token")
    try:
        answer = str(r.json()["proof"])
    except (ValueError, KeyError, TypeError):
        answer = ""
    if not secrets.compare_digest(answer.encode(), devices.proof(server.token, nonce).encode()):
        raise Unreachable(f"Whatever answers at {server.local or server.url} isn't {name}, so nothing was sent")


def _pick(server: Server) -> str:
    """The address to use now: the usual one, or the local one while that can't be reached."""
    usual, local = server.base, _base(server.local)
    if not local or usual == local:
        if _is_lan_base(usual):
            _check_local(server, usual)
        return usual
    if _answers(usual):
        if _is_lan_base(usual):
            _check_local(server, usual)
        return usual
    _check_local(server, local)
    return local


def _request(method, server: Server, path: str, **kw):
    base = _pick(server)
    try:
        r = requests.request(method, base + path, headers={"X-Token": server.token}, **kw)
    except requests.ConnectTimeout:
        raise Unreachable(f"Timed out reaching {clip(server.name)}. Is Tailscale on, and is the server running?")
    except requests.ConnectionError as e:
        raise Unreachable(f"Can't reach {clip(server.name)} at {server.url}. Is Tailscale on, and is the server running?",
                          maybe_sent=not _never_sent(e))
    except requests.ReadTimeout:
        raise Unreachable(f"{clip(server.name)} took too long to answer", maybe_sent=True)
    except requests.RequestException as e:
        raise ClientError(str(e))
    if not r.ok:
        raise ClientError(_error_text(r))
    return r


# the newest release any server has mentioned since this app started; the update banner shows it
server_latest = ""


def _hear(said):
    global server_latest
    said = str(said)
    if updates.newer(said, server_latest or __version__):
        server_latest = said


def events(server: Server):
    """Stays connected to the server, yielding once for every "still here" line. Ends or raises when it goes."""
    with _request("GET", server, "/events", stream=True, timeout=(6, 25)) as r:
        try:
            for line in r.iter_lines(chunk_size=1):
                if line:
                    _hear(json.loads(line).get("latest", ""))
                    yield
        except (requests.RequestException, ValueError) as e:
            raise Unreachable(f"Lost {clip(server.name)}: {e}")


def watch(server: Server, changed, stop, retry=5, old=30):
    """Calls `changed()` when the server is found and when it is lost, until `stop` is set."""
    there = None        # what `changed()` last reported; nothing yet
    while not stop.is_set():
        up, answers, wait = False, False, retry
        try:
            for _ in events(server):
                if stop.is_set():
                    return
                if not up:
                    up = there = True
                    changed()
        except Unreachable:
            pass
        except ClientError:         # it answers but has no such page (an older server), or refuses us
            wait, answers = old, True
            if there is not True:
                there = True
                changed()
        # lost, or not found at the first try (the window may still say Online from just before)
        if not answers and there is not False and not stop.is_set():
            there = False
            changed()
        stop.wait(wait)


def list_printers(server: Server):
    """-> (printer names, default printer)"""
    data = _request("GET", server, "/printers", timeout=(6, 30)).json()
    local = str(data.get("local", ""))
    if netutil.is_lan_ip(local.rsplit(":", 1)[0]) and local != server.local:
        server.local = local
        ClientConfig().set_local(server)
    _hear(data.get("latest", ""))             # older servers don't say
    return data.get("printers", []), data.get("default", "")


def saved_text(sheets: int) -> str:
    return f"{sheets} sheet{'' if sheets == 1 else 's'} of paper saved"


def print_file(server: Server, path, printer="", copies=1, duplex="", mono=False, paper="", pages="",
               orientation="", job_id="", nup=1, skip_blank=False) -> dict:
    p = Path(path)
    if not p.is_file():
        raise ClientError(f"File not found: {p}")
    mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    by_hand = duplex.startswith("hand-")          # "hand-long" / "hand-short"
    duplex = duplex.removeprefix("hand-")
    data = {"printer": printer, "copies": str(int(copies)), "duplex": duplex, "mono": "true" if mono else "false",
            "paper": paper, "pages": pages, "orientation": orientation,
            "nup": str(int(nup)), "skip_blank": "true" if skip_blank else "false"}
    if job_id:
        data["job_id"] = job_id
    if by_hand:
        data["by_hand"] = "true"
    with p.open("rb") as fh:
        result = _request("POST", server, "/print", data=data, files={"file": (p.name, fh, mime)},
                          timeout=(8, 300)).json()
    if (int(nup) > 1 or skip_blank) and "sheets_saved" not in result:
        result["warning"] = (f"{clip(server.name)} runs an older TailPrint Time, so the paper saver wasn't used. "
                             f"Update it there. {result.get('warning', '')}").strip()
    elif result.get("sheets_saved"):
        ClientConfig().add_saved(result["sheets_saved"])
    return result


def features(server: Server) -> set:
    """What this server can do beyond printing; empty for servers from before 1.4.7."""
    return set(_request("GET", server, "/session", timeout=(6, 20)).json().get("features", []))


def job_state(server: Server, job_id: str) -> dict:
    return _request("GET", server, f"/jobs/{urllib.parse.quote(job_id)}", timeout=(6, 30)).json()


def waiting_jobs(server: Server) -> list:
    return _request("GET", server, "/waiting", timeout=(6, 20)).json().get("jobs", [])


def flip_continue(server: Server, job_id: str) -> dict:
    return _request("POST", server, f"/waiting/{urllib.parse.quote(job_id)}/continue", timeout=(8, 300)).json()


def cancel(server: Server, job_id: str):
    _request("DELETE", server, f"/waiting/{urllib.parse.quote(job_id)}", timeout=(6, 30))
