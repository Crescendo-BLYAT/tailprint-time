"""The desktop notification for a newer release."""
import os
import subprocess

from . import APP_NAME, updates
from .paths import asset
from .util import IS_WIN, NO_WINDOW, notify

APP_ID = "Crescendo.TailPrintTime"      # setup's uninstaller removes its registry key

# title and text travel in the environment, so they are never read as part of the script
_TOAST = """
$m = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType = WindowsRuntime]
$x = $m::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$t = $x.GetElementsByTagName('text')
$null = $t.Item(0).AppendChild($x.CreateTextNode($env:TAILPRINT_TITLE))
$null = $t.Item(1).AppendChild($x.CreateTextNode($env:TAILPRINT_TEXT))
$m::CreateToastNotifier($env:TAILPRINT_APP_ID).Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""


def _windows_toast(title: str, text: str):
    """A Windows notification for a window that has no tray icon."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\AppUserModelId\\" + APP_ID) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(asset("icon.png")))
    env = dict(os.environ, TAILPRINT_TITLE=title, TAILPRINT_TEXT=text, TAILPRINT_APP_ID=APP_ID)
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST], env=env,
                     creationflags=NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def announce(version: str, show=None):
    """Says once that `version` is out. `show(title, text)` is the tray icon's own notification, if there is one."""
    try:
        if not updates.first_told(version):
            return
        title, text = f"Version {version} is out", "Open TailPrint Time to update."
        if show:
            show(title, text)
        elif IS_WIN:
            _windows_toast(title, text)
        else:
            notify(title, text)
    except Exception:
        pass        # a notification is never worth an error
