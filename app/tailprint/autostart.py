import plistlib
import shutil
import sys
from pathlib import Path

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "TailPrint"


def apply(enabled: bool):
    """'Start when I sign in': registry Run key on Windows, a LaunchAgent on macOS,
    ~/.config/autostart on Linux."""
    if sys.platform == "darwin":
        _apply_mac(enabled)
        return
    if sys.platform == "win32":
        if not getattr(sys, "frozen", False):
            return
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, _NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --minimized')
            else:
                try:
                    winreg.DeleteValue(k, _NAME)
                except FileNotFoundError:
                    pass
        return
    exe = shutil.which("tailprint-time-server-gui")
    path = Path.home() / ".config" / "autostart" / "tailprint-time-server.desktop"
    if enabled and exe:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[Desktop Entry]\nType=Application\nName=TailPrint Time Server\n"
                        f"Exec={exe}\nIcon=tailprint-time\nX-GNOME-Autostart-enabled=true\n")
    elif not enabled and path.exists():
        path.unlink()


def _apply_mac(enabled: bool):
    path = Path.home() / "Library" / "LaunchAgents" / "com.crescendo.tailprint.server.plist"
    if enabled and getattr(sys, "frozen", False):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps({"Label": path.stem, "RunAtLoad": True,
                                         "ProgramArguments": [sys.executable, "--minimized"]}))
    elif not enabled and path.exists():
        path.unlink()
