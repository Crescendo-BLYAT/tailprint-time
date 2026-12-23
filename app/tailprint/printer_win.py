"""Windows: install/remove/check the 'TailPrint Time' virtual printer (needs admin for install/remove)."""
import sys
from pathlib import Path

from .paths import bundle_dir
from .util import run

PRINTER_NAME = "TailPrint Time"


def scripts_dir() -> Path:
    if getattr(sys, "frozen", False):
        return bundle_dir() / "scripts"
    return Path(__file__).resolve().parent.parent / "packaging" / "windows" / "scripts"


def status() -> str:
    """'installed' | 'missing' | 'unknown'"""
    try:
        out = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                   f"(Get-Printer -Name '{PRINTER_NAME}' -ErrorAction SilentlyContinue).Name"], timeout=20)
        return "installed" if out.strip() == PRINTER_NAME else "missing"
    except Exception:
        return "unknown"


def _elevated(script: str) -> bool:
    import ctypes
    path = scripts_dir() / script
    rc = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", "powershell.exe", f'-NoProfile -ExecutionPolicy Bypass -File "{path}"', None, 0)
    return rc > 32


def install() -> bool:
    return _elevated("install-printer.ps1")


def remove() -> bool:
    return _elevated("remove-printer.ps1")


def send_test_page():
    run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         f"'TailPrint Time virtual printer test' | Out-Printer -Name '{PRINTER_NAME}'"], timeout=30)
