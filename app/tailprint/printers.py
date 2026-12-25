"""Printer discovery. Windows: through the spooler (any installed driver). Linux/Pi: through CUPS.
Either way every printer the OS knows about is available: USB, Wi-Fi/IPP, network, shared, label printers..."""
import json
import re
import shlex
import threading
import time
from dataclasses import dataclass

from .util import IS_WIN, run

_STATUS = {1: "Other", 2: "Unknown", 3: "Ready", 4: "Printing", 5: "Warming up", 6: "Stopped", 7: "Offline"}
_VIRTUAL_WORDS = ("microsoft print to pdf", "microsoft xps", "onenote", "fax", "anydesk", "send to", "pdf creator",
                  "cups-pdf", "print to file")
_VIRTUAL_PORTS = ("PORTPROMPT", "FILE", "NUL", "SHRFAX", "XPSPORT", "CUPS-PDF:", "FILE:")
_NETWORK_SCHEMES = ("ipp:", "ipps:", "http:", "https:", "socket:", "lpd:", "dnssd:", "smb:")

_PS = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
       "Get-CimInstance Win32_Printer | "
       "Select-Object Name,DriverName,PortName,Default,WorkOffline,PrinterStatus,Network | "
       "ConvertTo-Json -Compress")


@dataclass
class PrinterInfo:
    name: str
    driver: str = ""
    port: str = ""
    status: str = "Ready"
    is_default: bool = False
    virtual: bool = False
    network: bool = False


_cache = {"t": 0.0, "data": []}
_lock = threading.Lock()


def _is_virtual(name: str, driver: str, port: str) -> bool:
    s = f"{name} {driver}".lower()
    return any(w in s for w in _VIRTUAL_WORDS) or port.upper().startswith(_VIRTUAL_PORTS)


def _list_windows() -> list:
    out = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-Command", _PS], timeout=30).strip()
    raw = json.loads(out) if out else []
    if isinstance(raw, dict):
        raw = [raw]
    result = []
    for r in raw:
        name, driver, port = r.get("Name") or "", r.get("DriverName") or "", r.get("PortName") or ""
        status = "Offline" if r.get("WorkOffline") else _STATUS.get(r.get("PrinterStatus"), "Ready")
        result.append(PrinterInfo(name, driver, port, status, bool(r.get("Default")),
                                  _is_virtual(name, driver, port), bool(r.get("Network"))))
    return result


def _lp_try(cmd, timeout=15) -> str:
    try:
        return run(cmd, timeout=timeout)
    except Exception:
        return ""


def _list_linux() -> list:
    out = run(["lpstat", "-e"], timeout=20)  # raises if CUPS isn't running / installed
    names = [l.strip() for l in out.splitlines() if l.strip()]
    default = ""
    d = _lp_try(["lpstat", "-d"])
    if ":" in d:
        default = d.split(":", 1)[1].strip()
    uris = {}
    for l in _lp_try(["lpstat", "-v"]).splitlines():
        m = re.match(r"device for (\S+): (.+)$", l.strip())
        if m:
            uris[m.group(1)] = m.group(2)
    status = {}
    for l in _lp_try(["lpstat", "-p"]).splitlines():
        m = re.match(r"printer (\S+) (.*)$", l.strip())
        if m:
            rest = m.group(2)
            status[m.group(1)] = ("Offline" if "disabled" in rest
                                  else "Printing" if rest.startswith("now printing") else "Ready")
    result = []
    for n in names:
        model = ""
        opts = _lp_try(["lpoptions", "-p", n])
        try:
            for tok in shlex.split(opts):
                if tok.startswith("printer-make-and-model="):
                    model = tok.split("=", 1)[1]
        except ValueError:
            pass
        uri = uris.get(n, "")
        result.append(PrinterInfo(n, model, uri.split("?")[0], status.get(n, "Ready"), n == default,
                                  _is_virtual(n, model, uri), uri.lower().startswith(_NETWORK_SCHEMES)))
    return result


def list_printers(force: bool = False) -> list:
    with _lock:
        if not force and time.time() - _cache["t"] < 8:
            return _cache["data"]
        result = _list_windows() if IS_WIN else _list_linux()
        result.sort(key=lambda p: (p.virtual, p.name.lower()))
        _cache.update(t=time.time(), data=result)
        return result


# ---------- is something wrong with the printer? ----------
_ALERTS = (("offline", "is off or not connected"), ("media-empty", "is out of paper"),
           ("media-needed", "is out of paper"), ("media-jam", "has a paper jam"), ("door-open", "has a cover open"),
           ("cover-open", "has a cover open"), ("marker-supply-empty", "is out of ink or toner"),
           ("toner-empty", "is out of ink or toner"))
_CUPS_MESSAGES = ("waiting for printer to become available", "unable to locate printer", "printer is not connected",
                  "the printer is not responding", "the printer may not exist")


def cups_problem(listing: str) -> str:
    """Reads `lpstat -l -p NAME`. Only the status line, its message and the alerts count: the
    description and location are free text."""
    lines = [l.strip().lower() for l in listing.splitlines() if l.strip()]
    for l in lines:
        if l.startswith("alerts:"):
            for key, text in _ALERTS:
                if key in l:
                    return text
        if l.startswith(_CUPS_MESSAGES):
            return "is off or not connected"
    if lines and lines[0].startswith("printer ") and " disabled " in lines[0]:
        return "is paused on the server"
    return ""


def windows_problem(info: dict) -> str:
    """info: Win32_Printer's WorkOffline / PrinterStatus / DetectedErrorState plus `jobs`: the queued jobs'
    statuses and Get-Printer's own PrinterStatus."""
    jobs = " ".join(info.get("jobs") or []).lower()
    error = info.get("error")
    if info.get("offline") or info.get("status") == 7 or error == 9 or "offline" in jobs:
        return "is off or not connected"
    if error == 4 or "paperout" in jobs:
        return "is out of paper"
    if error == 8 or "paperjam" in jobs:
        return "has a paper jam"
    if error == 7:
        return "has a cover open"
    if error == 6:
        return "is out of ink or toner"
    if info.get("status") == 6:
        return "has stopped"
    if "paused" in jobs:
        return "is paused on the server"
    if any(w in jobs for w in ("error", "userintervention", "blocked")):
        return "is reporting an error (is it switched on?)"
    return ""


def _windows_info(name: str, tag: str = "") -> dict:
    """What Windows says about a printer and its queue. With `tag`, also whether a document of that
    name is still in the queue ("mine")."""
    quoted = name.replace("'", "''")
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
              f"$n = '{quoted}'; $p = Get-CimInstance Win32_Printer | Where-Object {{ $_.Name -eq $n }}; "
              "$q = @(Get-PrintJob -PrinterName $n -ErrorAction SilentlyContinue); "
              f"$mine = @($q | Where-Object {{ '{tag}' -and $_.DocumentName -like '*{tag}*' }}).Count; "
              "$j = @($q | ForEach-Object { [string]$_.JobStatus }); "
              "$j += [string](Get-Printer -Name $n -ErrorAction SilentlyContinue).PrinterStatus; "
              "@{offline=[bool]$p.WorkOffline; status=$p.PrinterStatus; error=$p.DetectedErrorState; jobs=$j; "
              "mine=$mine} | ConvertTo-Json -Compress")
    out = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], timeout=20)
    return json.loads(out)


def job_state(name: str, tag: str, spooled=()):
    """-> ("printing" | "problem" | "done", what's wrong). Only what the print system itself says: "done"
    means the job has left the queue, not that anyone saw paper come out. Raises if it can't be asked."""
    if IS_WIN:
        info = _windows_info(name, re.sub(r"[^A-Za-z0-9-]", "", tag))
        queued, wrong = bool(info.get("mine")), windows_problem(info)
    else:
        waiting = run(["lpstat", "-W", "not-completed", "-o", name], timeout=10)
        ids = {line.split()[0] for line in waiting.splitlines() if line.strip()}
        queued = any(i in ids for i in spooled)
        wrong = cups_problem(run(["lpstat", "-l", "-p", name], timeout=10))
    if wrong:
        return "problem", wrong
    return ("printing" if queued else "done"), ""


def problem(name: str, wait: float = 3.0) -> str:
    """What's wrong with the printer, e.g. "is out of paper", or "" if nothing is known to be.
    Waits a moment first: a switched-off printer is often only noticed once a job reaches it."""
    try:
        time.sleep(wait)
        if not IS_WIN:
            return cups_problem(run(["lpstat", "-l", "-p", name], timeout=10))
        return windows_problem(_windows_info(name))
    except Exception:
        return ""  # never turn a job that was accepted into a failure


def enabled_printers(cfg) -> list:
    return [p for p in list_printers() if cfg.printer_enabled(p.name, p.virtual)]


def default_printer_name(cfg) -> str:
    enabled = enabled_printers(cfg)
    want = cfg.get("default_printer")
    for p in enabled:
        if p.name == want:
            return p.name
    for p in enabled:
        if p.is_default:
            return p.name
    return enabled[0].name if enabled else ""
