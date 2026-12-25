"""Stops the computer from going to sleep on its own while the print server is running.
It does not override closing a laptop lid or choosing Sleep; the screen can still turn off."""
import logging
import os
import shutil
import subprocess

from .util import IS_MAC, IS_WIN

log = logging.getLogger("tailprint.keepawake")
_ES_CONTINUOUS, _ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def acquire():
    """Call from the thread that stays alive as long as the server (Windows ties the request to it).
    Returns a handle for release()."""
    try:
        if IS_WIN:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)
            return True
        if IS_MAC:  # -w: ends by itself if this process dies
            return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        if shutil.which("systemd-inhibit"):  # tail --pid: ends by itself if this process dies
            return subprocess.Popen(
                ["systemd-inhibit", "--what=sleep:idle", "--who=TailPrint Time",
                 "--why=Print server is running", "tail", f"--pid={os.getpid()}", "-f", "/dev/null"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        log.exception("couldn't keep the computer awake")
    return None


def release(handle):
    if handle is None:
        return
    try:
        if IS_WIN:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS)
        elif IS_MAC:
            handle.terminate()
        else:
            os.killpg(handle.pid, 15)  # systemd-inhibit and the command it runs
        if not IS_WIN:
            handle.wait(timeout=3)
    except Exception:
        pass
