import logging
import os
import sys
import time


def _single_instance() -> bool:
    if os.name == "nt":
        import ctypes
        _single_instance.handle = ctypes.windll.kernel32.CreateMutexW(None, False, "TailPrintSingleInstance")
        return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    import fcntl
    from .paths import data_dir
    _single_instance.handle = open(data_dir() / "server-gui.lock", "w")
    try:
        fcntl.flock(_single_instance.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def main():
    # windowed .exe has no stdout/stderr
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("The GUI needs Tk. Install it with: sudo apt install python3-tk\n"
                 "(or use the command line version: tailprint-time-server)")

    if "--appdata" in sys.argv:  # the startup task says whose settings to use
        os.environ["APPDATA"] = sys.argv[sys.argv.index("--appdata") + 1]
    headless = "--background" in sys.argv

    from .paths import data_dir
    logging.basicConfig(filename=str(data_dir() / ("background.log" if headless else "tailprint.log")),
                        level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from . import background
    if headless:
        background.run()
        return

    if not _single_instance():
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "TailPrint Time Server is already running. "
                                                "Look for its icon in the system tray.", "TailPrint Time Server", 0x40)
        else:
            print("TailPrint Time Server is already running (or the systemd service is using this config).")
        return

    import customtkinter as ctk
    from . import autostart
    from .config import Config
    from .jobs import JobLog
    from .server_gui import App
    from .service import PrintService

    app_lock = None
    for _ in range(10):  # the background server looks at this lock for an instant now and then
        app_lock = background.lock_app()
        if app_lock:
            break
        time.sleep(0.1)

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


if __name__ == "__main__":
    main()
