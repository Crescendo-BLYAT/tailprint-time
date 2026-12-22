import sys

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_NAME = "TailPrint"


def apply(enabled: bool):
    """Add/remove the per-user 'start with Windows' entry (only for the installed .exe)."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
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
