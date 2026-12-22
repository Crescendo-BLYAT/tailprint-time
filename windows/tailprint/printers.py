"""Printer discovery through Windows itself, so ANY printer with an installed driver works:
USB, Wi-Fi/IPP, WSD, shared network printers, label printers, PDF printers..."""
import json
import threading
import time
from dataclasses import dataclass

from .util import run

_STATUS = {1: "Other", 2: "Unknown", 3: "Ready", 4: "Printing", 5: "Warming up", 6: "Stopped", 7: "Offline"}
_VIRTUAL_WORDS = ("microsoft print to pdf", "microsoft xps", "onenote", "fax", "anydesk", "send to", "pdf creator")
_VIRTUAL_PORTS = ("PORTPROMPT", "FILE", "NUL", "SHRFAX", "XPSPORT")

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


def list_printers(force: bool = False) -> list:
    with _lock:
        if not force and time.time() - _cache["t"] < 8:
            return _cache["data"]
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
        result.sort(key=lambda p: (p.virtual, p.name.lower()))
        _cache.update(t=time.time(), data=result)
        return result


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
