"""Windows: run the print server from startup, before anyone signs in.

A scheduled task starts `TailPrintTimeServer.exe --background` at boot, as your own account without
storing your password. It serves with no window, and steps aside while the normal app is open."""
import logging
import os
import subprocess
import sys
import time

from . import logs
from .paths import bundle_dir, data_dir
from .util import IS_WIN, NO_WINDOW

log = logging.getLogger("tailprint.background")


def available() -> bool:
    return IS_WIN and bool(getattr(sys, "frozen", False))


def marker():
    """Written by background-on.ps1 once the task exists."""
    return data_dir() / "background-task"


def enabled() -> bool:
    return marker().exists()


def set_enabled(on: bool) -> bool:
    """Creates or deletes the task. Triggers a UAC prompt; False if it couldn't be started."""
    import ctypes
    script = bundle_dir() / "scripts" / ("background-on.ps1" if on else "background-off.ps1")
    args = f'-NoProfile -ExecutionPolicy Bypass -File "{script}" -Marker "{marker()}"'
    if on:
        user = subprocess.run(["whoami"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout.strip()
        args += f' -Exe "{sys.executable}" -User "{user}" -AppData "{os.environ.get("APPDATA", "")}"'
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", args, None, 0) > 32


def lock_app():
    """Held by the windowed app for as long as it runs. Returns None if someone else holds it."""
    f = open(data_dir() / "server-app.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def app_is_open() -> bool:
    f = lock_app()
    if f is None:
        return True
    f.close()
    return False


def run(poll=2.0, stop=lambda: False):
    from .config import Config
    from .jobs import JobLog
    from .service import PrintService

    service = None
    logs.apply(Config().get("debug_log"), "background.log")
    log.info("background server started")
    while not stop():
        try:
            if app_is_open():
                if service:
                    service.stop()
                    service = None
                    log.info("the app is open: stepping aside")
            elif service is None or service.state in ("stopped", "error"):
                if service:
                    log.warning("server stopped: %s", service.error)
                cfg = Config()                              # re-read what the app may have changed
                logs.apply(cfg.get("debug_log"), "background.log")
                service = PrintService(cfg, JobLog())
                service.start()
        except Exception:
            log.exception("background loop")
        time.sleep(poll)
    if service:
        service.stop()
