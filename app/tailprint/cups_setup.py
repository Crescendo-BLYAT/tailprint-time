"""Linux: make a TailPrint Time server's printers appear in every app's Print dialog (CUPS queues)."""
import json
import os
import re
import subprocess
import urllib.parse
from pathlib import Path

from . import client as cl

CONF_DIR = Path(os.environ.get("TAILPRINT_CUPS_DIR", "/etc/tailprint-time"))
CONF = CONF_DIR / "cups-servers.json"
BACKEND = Path(os.environ.get("TAILPRINT_CUPS_BACKEND", "/usr/lib/cups/backend/tailprint"))
PPD = Path(os.environ.get("TAILPRINT_CUPS_PPD", "/usr/share/tailprint-time/tailprint.ppd"))


def _priv(cmd, input=None, capture=False):
    prefix = [] if os.geteuid() == 0 else ["sudo"]
    if capture:
        r = subprocess.run(prefix + cmd, input=input, capture_output=True, text=input is None)
    else:  # keep tool output (e.g. `tee` echoing the config with the token) off the terminal
        r = subprocess.run(prefix + cmd, input=input, stdout=subprocess.DEVNULL)
    if r.returncode != 0:
        raise cl.ClientError(f"`{' '.join(cmd[:2])}` failed" + (f": {r.stderr.strip()}" if capture and r.stderr else ""))
    return r


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "server"


def _queue(key: str, printer: str) -> str:
    return "TailPrint-" + re.sub(r"[^A-Za-z0-9_-]+", "-", f"{key}-{printer}").strip("-")


def _read_conf() -> dict:
    try:
        return json.loads(CONF.read_text(encoding="utf-8"))
    except PermissionError:
        out = _priv(["cat", str(CONF)], capture=True).stdout
        return json.loads(out)
    except (OSError, ValueError):
        return {"servers": {}}


def _write_conf(conf: dict):
    _priv(["mkdir", "-p", str(CONF_DIR)])
    _priv(["tee", str(CONF)], input=json.dumps(conf, indent=2).encode())
    _priv(["chown", "root:lp", str(CONF)])
    _priv(["chmod", "640", str(CONF)])


def queues_for(key=None) -> list:
    """[(queue name, device uri)] of TailPrint queues."""
    try:
        out = subprocess.run(["lpstat", "-v"], capture_output=True, text=True).stdout
    except FileNotFoundError:
        return []
    found = []
    for line in out.splitlines():
        m = re.match(r"device for (\S+): (tailprint://.+)$", line.strip())
        if m and (key is None or m.group(2).startswith(f"tailprint://{key}/")):
            found.append((m.group(1), m.group(2)))
    return found


def add(server: cl.Server, only=None) -> list:
    if not BACKEND.exists() or not PPD.exists():
        raise cl.ClientError("The CUPS plug-in isn't installed (it ships in the .deb package: "
                             "sudo apt install ./tailprint-time_*.deb)")
    names, _ = cl.list_printers(server)  # also checks address + token
    if only:
        missing = [n for n in only if n not in names]
        if missing:
            raise cl.ClientError(f"Server has no printer(s): {', '.join(missing)}. Available: {', '.join(names)}")
        names = list(only)
    if not names:
        raise cl.ClientError("That server has no printers enabled")
    key = _key(server.name)
    conf = _read_conf()
    conf.setdefault("servers", {})[key] = {"name": server.name, "url": server.url, "token": server.token,
                                    "local": server.local}
    _write_conf(conf)
    created = []
    for p in names:
        q = _queue(key, p)
        _priv(["lpadmin", "-p", q, "-E", "-v", f"tailprint://{key}/{urllib.parse.quote(p)}", "-P", str(PPD),
               "-D", f"{p} on {server.name} (TailPrint Time)", "-L", server.name,
               "-o", "printer-is-shared=false"])
        created.append(q)
    return created


def remove(server_name: str) -> list:
    key = _key(server_name)
    removed = []
    for q, _ in queues_for(key):
        _priv(["lpadmin", "-x", q])
        removed.append(q)
    conf = _read_conf()
    if conf.get("servers", {}).pop(key, None) is not None:
        _write_conf(conf)
    return removed
