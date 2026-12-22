import threading

import pystray
from PIL import Image

from .paths import asset


class Tray:
    def __init__(self, post):
        """post(cmd) is called from the tray thread; the GUI thread handles it."""
        self.post = post
        self.icon = pystray.Icon(
            "TailPrintTime", Image.open(asset("tray.png")), "TailPrint Time",
            menu=pystray.Menu(
                pystray.MenuItem("Open TailPrint Time", lambda: post(("show",)), default=True),
                pystray.MenuItem("Print test page", lambda: post(("testpage",))),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", lambda: post(("quit",))),
            ))

    def start(self) -> bool:
        try:
            self.icon.run_detached()
            return True
        except Exception:
            return False

    def notify(self, title, message):
        try:
            self.icon.notify(message, title)
        except Exception:
            pass

    def stop(self):
        try:
            self.icon.stop()
        except Exception:
            pass
