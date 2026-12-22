import os
import sys
from pathlib import Path


def bundle_dir() -> Path:
    """Folder holding bundled resources (PyInstaller) or the project root (dev)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def asset(name: str) -> Path:
    return bundle_dir() / "tailprint" / "assets" / name


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    d = Path(base) / "TailPrint"
    d.mkdir(parents=True, exist_ok=True)
    return d
