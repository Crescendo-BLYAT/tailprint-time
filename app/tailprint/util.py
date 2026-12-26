import os
import shutil
import subprocess
import sys

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0


def run(cmd, timeout=60) -> str:
    env = None
    if not IS_WIN and os.path.basename(cmd[0]) == "lpstat":  # lpstat is translated; we parse the English text
        lang = "en_US.UTF-8" if IS_MAC else "C.UTF-8"
        env = {**os.environ, "LANG": lang, "LC_ALL": lang, "LANGUAGE": "en", "SOFTWARE": ""}
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, creationflags=NO_WINDOW, env=env)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{os.path.basename(cmd[0])} failed ({r.returncode})")
    return r.stdout


def open_path(target: str):
    """Open a folder / URL with the desktop's default handler."""
    try:
        if IS_WIN:
            os.startfile(target)  # noqa
        else:
            subprocess.Popen(["open" if IS_MAC else "xdg-open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def notify(title: str, message: str):
    """Desktop notification on Linux and macOS (Windows uses the tray icon)."""
    if IS_MAC:  # text is passed as arguments, never pasted into the script
        subprocess.Popen(["osascript", "-e", "on run a", "-e",
                          "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run",
                          "--", title, message], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if not IS_WIN and shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "TailPrint Time", "-i", "tailprint-time", title, message],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------- names that are too long to show (the full name stays wherever it is edited or chosen) ----------
def ellipsize(text, width, measure) -> str:
    """One line no wider than `width`, ending in "…" if something had to go. `measure(text)` gives a width."""
    text = " ".join(str(text).split())
    if measure(text) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if measure(text[:middle].rstrip() + "…") <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


def clip(name, most=30) -> str:
    """A name inside a sentence, at most `most` characters. Only for names: never for messages or addresses."""
    return ellipsize(name, most, len)
