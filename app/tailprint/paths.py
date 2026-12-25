import os
import sys
from pathlib import Path

from .util import IS_MAC, IS_WIN


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Folder holding bundled resources (PyInstaller) or the app/ folder (dev)."""
    if _frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def asset(name: str) -> Path:
    if _frozen():
        return bundle_dir() / "tailprint" / "assets" / name
    return Path(__file__).resolve().parent / "assets" / name


def data_dir() -> Path:
    if IS_WIN:
        base = Path(os.environ.get("APPDATA") or Path.home()) / "TailPrint"
    elif IS_MAC and not os.environ.get("XDG_CONFIG_HOME"):
        base = Path.home() / "Library" / "Application Support" / "TailPrint Time"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tailprint-time"
    base.mkdir(parents=True, exist_ok=True)
    return base
