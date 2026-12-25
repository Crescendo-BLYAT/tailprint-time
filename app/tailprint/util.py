import os
import shutil
import subprocess
import sys

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0


def run(cmd, timeout=60) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{os.path.basename(cmd[0])} failed ({r.returncode})")
    return r.stdout


def open_path(target: str):
    """Open a folder / URL with the desktop's default handler."""
    try:
        if IS_WIN:
            os.startfile(target)  # noqa
        else:
            subprocess.Popen(["xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def notify(title: str, message: str):
    """Desktop notification on Linux (Windows uses the tray icon)."""
    if not IS_WIN and shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "TailPrint Time", "-i", "tailprint-time", title, message],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
