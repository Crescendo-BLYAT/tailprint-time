"""Windows background agent. Watches the virtual printer's output file; every job printed to the
'TailPrint Time' printer opens the TailPrint Time Client (or is sent straight to your default printer)."""
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import client as cl
from . import spool
from .paths import asset

try:
    import pystray
    from PIL import Image
except Exception:  # no tray backend (e.g. tests on Linux)
    pystray = None


def spawn_gui(job: Path):
    """Open the client window with the job loaded (it deletes the file after a successful print)."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--delete-after", str(job)]
    else:
        cmd = [sys.executable, "-m", "tailprint.client_gui_main", "--delete-after", str(job)]
    subprocess.Popen(cmd, close_fds=True)


class Agent:
    def __init__(self, spawn=spawn_gui, poll=1.0):
        self.spawn = spawn
        self.poll = poll
        self.stop_event = threading.Event()
        self.icon = None
        self._last = None
        self.notify = lambda title, msg: None

    # ---- watching ----
    def next_job(self):
        """Returns the path of a finished job (moved out of the printer's file) or None."""
        src = spool.incoming()
        try:
            st = src.stat()
        except FileNotFoundError:
            self._last = None
            return None
        sig = (st.st_size, st.st_mtime_ns)
        if st.st_size == 0 or sig != self._last:   # still being written: look again next time
            self._last = sig
            return None
        dest = spool.jobs_dir() / f"job-{datetime.now():%Y%m%d-%H%M%S}-{time.time_ns() % 100000}.pdf"
        try:
            os.replace(src, dest)                  # fails while the spooler still has the file open
        except OSError:
            return None
        self._last = None
        return dest

    def handle(self, job: Path):
        cfg = cl.ClientConfig()
        if cfg.data.get("agent_auto"):
            threading.Thread(target=self._send_direct, args=(job,), daemon=True).start()
        else:
            self.spawn(job)

    def _send_direct(self, job: Path):
        try:
            cfg = cl.ClientConfig()
            server = cfg.find(None)
            _, default = cl.list_printers(server)
            cl.print_file(server, job, printer=default)
            job.unlink(missing_ok=True)
            self.notify("Printed ✔", f"Sent to {default or server.name} on {server.name}")
        except cl.ClientError as e:
            self.notify("TailPrint Time: print failed", str(e))
            self.spawn(job)                       # let the user fix it in the window

    def cleanup(self, days=3):
        cutoff = time.time() - days * 86400
        for f in spool.jobs_dir().glob("job-*.pdf"):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
            except OSError:
                pass

    def watch(self):
        self.cleanup()
        while not self.stop_event.is_set():
            job = self.next_job()
            if job:
                self.handle(job)
            self.stop_event.wait(self.poll)

    # ---- tray ----
    def _toggle_auto(self, icon=None, item=None):
        cfg = cl.ClientConfig()
        cfg.data["agent_auto"] = not cfg.data.get("agent_auto")
        cfg.save()

    def run(self):
        threading.Thread(target=self.watch, daemon=True).start()
        if pystray is None:
            while not self.stop_event.wait(1):
                pass
            return
        menu = pystray.Menu(
            pystray.MenuItem("Open TailPrint Time Client", lambda: self._open_client(), default=True),
            pystray.MenuItem("Send straight to my default printer",
                             self._toggle_auto, checked=lambda item: bool(cl.ClientConfig().data.get("agent_auto"))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda: self.quit()))
        self.icon = pystray.Icon("TailPrintTimeAgent", Image.open(asset("tray.png")),
                                 "TailPrint Time (virtual printer)", menu)
        self.notify = lambda t, m: self.icon.notify(m, t)
        self.icon.run()

    def _open_client(self):
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable], close_fds=True)
        else:
            subprocess.Popen([sys.executable, "-m", "tailprint.client_gui_main"], close_fds=True)

    def quit(self):
        self.stop_event.set()
        if self.icon:
            self.icon.stop()


def main():
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.CreateMutexW(None, False, "TailPrintAgentSingleInstance")
        if ctypes.windll.kernel32.GetLastError() == 183:
            return
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    Agent().run()
