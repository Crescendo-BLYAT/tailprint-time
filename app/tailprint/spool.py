"""Folders used by the Windows virtual printer ("TailPrint Time" printer -> agent)."""
import os
import tempfile
from pathlib import Path


def root() -> Path:
    base = os.environ.get("PROGRAMDATA") or str(Path(tempfile.gettempdir()) / "TailPrintTime-dev")
    return Path(base) / "TailPrintTime"


def spool_dir() -> Path:
    return root() / "spool"


def incoming() -> Path:
    """The file the printer's port writes every job into (Windows 'Local Port' = a file path)."""
    return spool_dir() / "incoming.pdf"


def jobs_dir() -> Path:
    d = root() / "jobs"
    d.mkdir(parents=True, exist_ok=True)
    return d
