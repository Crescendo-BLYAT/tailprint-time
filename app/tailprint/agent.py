"""Windows background helper (tray icon). Watches the virtual printer's output file; every job printed to the
'TailPrint Time' printer is sent straight to your default server/printer (or opens a small dialog)."""
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import client as cl
from . import logs, papers, sending, spool, update_notify, updates
from .client_activity import ActivityLog
from .paths import asset

try:
    import pystray
    from PIL import Image
except Exception:  # no tray backend (e.g. tests on Linux)
    pystray = None

log = logging.getLogger("tailprint.agent")


def _sync_log():
    """Follow the client app's "Save a debug log" switch, also while running."""
    try:
        logs.apply(cl.ClientConfig().data.get("debug_log"), "agent.log")
    except OSError:
        pass


def spawn_gui(job: Path):
    """Open the small print dialog with the job loaded (it deletes the file after a successful print)."""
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
        self._shown_auto = None
        self.activity = ActivityLog()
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
        size_kb = max(1, job.stat().st_size // 1024)
        log.info("job received: %s (%s KB)", job.name, size_kb)
        self.activity.add(f"Print job received from Windows ({size_kb} KB)")
        cfg = cl.ClientConfig()
        if cfg.data.get("agent_auto", True):
            threading.Thread(target=self._send_direct, args=(job,), daemon=True).start()
        else:
            self.spawn(job)

    def _send_direct(self, job: Path):
        try:
            cfg = cl.ClientConfig()
            pr = cfg.prefs()
            server = cfg.find(pr["server"] or None)
            try:
                names, default = cl.list_printers(server)
                printer = pr["printer"] if pr["printer"] in names else default
            except cl.Unreachable:
                printer = pr["printer"]
            r = self._deliver(server, job, printer, pr)
            job.unlink(missing_ok=True)
            msg = f"Sent to {printer or 'the default printer'} on {server.name}"
            if r.get("sheets_saved"):
                msg += f" · {cl.saved_text(r['sheets_saved'])}"
            log.info("%s: %s", server.name, r["status"])
            if r["status"] == "waiting":
                self.activity.add("⏳ " + r["warning"], ok=False)
                self.notify("Saved for later", r["warning"])
            elif r["status"] == "held":
                self.activity.add(f"✔ Held on {server.name} until you scan the QR code on the printer")
                self.notify("Held on the server", "Scan the QR code on the printer to print it.")
            elif r["status"] == "flip":
                self.activity.add("✔ First side sent. " + r["instructions"])
                self.notify("Turn the paper over", "Then press Continue on the Waiting page.")
                self._open_client("--waiting")
            elif r.get("warning"):
                self.activity.add("⚠ " + r["warning"], ok=False)
                self.notify("Check the printer", r["warning"])
            else:
                self.activity.add("✔ " + msg)
                self.notify("Printed", msg)
        except Exception as e:
            log.exception("auto send failed")
            self.activity.add(f"✘ Couldn't send: {e}", ok=False)
            self.notify("TailPrint Time: print failed", str(e))
            self.spawn(job)                       # let the user fix it in the dialog

    def _deliver(self, server, job, printer, pr) -> dict:
        # if the server is off, names can't be asked: it uses its default printer then
        return sending.send(server, job, printer=printer, copies=pr["copies"], duplex=pr["duplex"], mono=pr["mono"],
                            paper=pr["paper"] or papers.from_pdf(job), orientation=pr["orientation"],
                            nup=pr["nup"], skip_blank=pr["skip_blank"])

    def follow_up(self):
        """Sends what was kept while a server was off, and says when a print is ready."""
        while not self.stop_event.wait(10):
            try:
                for title, message, _ok in sending.tick():
                    self.notify(title, message[:250])
            except Exception:
                log.exception("follow up")

    def watch_releases(self):
        """Says when a newer release is out, also with the window closed."""
        while not self.stop_event.wait(60):
            update_notify.announce(updates.check(), self.notify if self.icon else None)
            self.stop_event.wait(60 * 60)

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
            try:
                _sync_log()
                job = self.next_job()
                if job:
                    self.handle(job)
                self._sync_menu()
            except Exception:
                log.exception("watch loop")
            self.stop_event.wait(self.poll)

    # ---- tray ----
    def _auto_on(self) -> bool:
        try:
            return bool(cl.ClientConfig().data.get("agent_auto", True))
        except Exception:
            return True

    def _sync_menu(self):
        """The client app can change the setting too: keep the menu's check mark in step with it."""
        if self.icon is None:
            return
        cur = self._auto_on()
        if cur != self._shown_auto:
            self._shown_auto = cur
            self.icon.update_menu()

    def _toggle_auto(self, icon=None, item=None):
        cfg = cl.ClientConfig()
        cfg.data["agent_auto"] = not cfg.data.get("agent_auto", True)
        cfg.save()
        self._shown_auto = cfg.data["agent_auto"]
        self.activity.add("Virtual printer: " + ("send straight to the default printer" if self._shown_auto
                                                 else "ask before printing"))
        if self.icon:
            self.icon.update_menu()

    def run(self):
        threading.Thread(target=self.watch, daemon=True).start()
        threading.Thread(target=self.follow_up, daemon=True).start()
        threading.Thread(target=self.watch_releases, daemon=True).start()
        if pystray is None:
            while not self.stop_event.wait(1):
                pass
            return
        self._shown_auto = self._auto_on()
        menu = pystray.Menu(
            pystray.MenuItem("Open TailPrint Time Client", lambda icon, item: self._open_client(), default=True),
            pystray.MenuItem("Send straight to my default printer", self._toggle_auto,
                             checked=lambda item: self._auto_on()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda icon, item: self.quit()))
        self.icon = pystray.Icon("TailPrintTimeAgent", Image.open(asset("tray.png")),
                                 "TailPrint Time (virtual printer)", menu)
        self.notify = lambda t, m: self.icon.notify(m, t)
        self.icon.run()

    def _open_client(self, *args):
        if getattr(sys, "frozen", False):
            subprocess.Popen([sys.executable, *args], close_fds=True)
        else:
            subprocess.Popen([sys.executable, "-m", "tailprint.client_gui_main", *args], close_fds=True)

    def quit(self):
        self.stop_event.set()
        if self.icon:
            self.icon.stop()


def _dpi_aware():
    """Without this Windows bitmap-scales the tray menu on high-DPI screens (blurry text)."""
    if os.name != "nt":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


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
    _dpi_aware()
    _sync_log()
    log.info("agent started")
    Agent().run()
