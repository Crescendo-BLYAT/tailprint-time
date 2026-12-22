import logging
import os
import sys


def _single_instance() -> bool:
    if os.name != "nt":
        return True
    import ctypes
    _single_instance.handle = ctypes.windll.kernel32.CreateMutexW(None, False, "TailPrintSingleInstance")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def main():
    # windowed .exe has no stdout/stderr
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    from .paths import data_dir
    logging.basicConfig(filename=str(data_dir() / "tailprint.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if not _single_instance():
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "TailPrint Time is already running. Look for its icon in the system tray.",
                                             "TailPrint Time", 0x40)
        return

    import customtkinter as ctk
    from . import autostart
    from .config import Config
    from .gui import App
    from .jobs import JobLog
    from .service import PrintService

    cfg, jobs = Config(), JobLog()
    try:
        autostart.apply(cfg.get("start_with_windows"))
    except Exception:
        logging.exception("autostart")

    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    service = PrintService(cfg, jobs)
    app = App(cfg, service, jobs)
    service.on_job = app.on_job
    service.start()
    if "--minimized" in sys.argv and cfg.get("start_minimized") and app.tray_ok:
        app.withdraw()
    app.mainloop()
