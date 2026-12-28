import socket
import threading
import time

import uvicorn

from . import keepawake, updates
from .api import create_app


def wait_for_port(port: int, timeout: float):
    """Gives a server that is just shutting down (the background one) a moment to let go of the port."""
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if hasattr(socket, "SO_REUSEADDR") and not hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # not on Windows: it would share the port
            try:
                s.bind(("0.0.0.0", port))
                return
            except OSError:
                time.sleep(0.3)


class PrintService:
    """Runs the HTTP server in a background thread so the GUI stays responsive."""

    def __init__(self, cfg, jobs):
        self.cfg, self.jobs = cfg, jobs
        self.on_job = lambda job: None
        self.error = ""
        self._server = None
        self._thread = None

    @property
    def state(self) -> str:
        if self._thread and self._thread.is_alive():
            return "running" if self._server and self._server.started else "starting"
        return "error" if self.error else "stopped"

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self.error = ""
        app = self._app = create_app(self.cfg, self.jobs, lambda j: self.on_job(j))
        config = uvicorn.Config(app, host="0.0.0.0", port=int(self.cfg.get("port")), log_config=None,
                                timeout_graceful_shutdown=3)
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._run, daemon=True, name="tailprint-http")
        self._thread.start()
        threading.Thread(target=self._watch_releases, args=(self._server,), daemon=True).start()

    @staticmethod
    def _watch_releases(server):
        """The server stays on, so it looks for a new release every quarter hour (also with no window open) and
        tells the apps that connect to it."""
        while not server.should_exit:
            updates.check(max_age=updates.HOUR / 4)
            end = time.time() + updates.HOUR / 4
            while time.time() < end and not server.should_exit:
                time.sleep(1)

    def _run(self):
        wait_for_port(int(self.cfg.get("port")), 8)
        awake = keepawake.acquire() if self.cfg.get("keep_awake") else None
        try:
            self._server.run()
        except BaseException as e:  # uvicorn exits via SystemExit when the port is taken
            self.error = f"Couldn't start (is port {self.cfg.get('port')} already in use?)" \
                if isinstance(e, SystemExit) else str(e)
        else:
            if not self._server.started:
                self.error = f"Couldn't start (is port {self.cfg.get('port')} already in use?)"
        finally:
            keepawake.release(awake)

    def stop(self):
        if self._server:
            self._app.state.closing.set()
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=12)
        self.error = ""

    def restart(self):
        self.stop()
        time.sleep(0.3)
        self.start()
