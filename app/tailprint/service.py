import threading
import time

import uvicorn

from .api import create_app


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
        app = create_app(self.cfg, self.jobs, lambda j: self.on_job(j))
        config = uvicorn.Config(app, host="0.0.0.0", port=int(self.cfg.get("port")), log_config=None)
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._run, daemon=True, name="tailprint-http")
        self._thread.start()

    def _run(self):
        try:
            self._server.run()
        except BaseException as e:  # uvicorn exits via SystemExit when the port is taken
            self.error = f"Couldn't start (is port {self.cfg.get('port')} already in use?)" \
                if isinstance(e, SystemExit) else str(e)
        else:
            if not self._server.started:
                self.error = f"Couldn't start (is port {self.cfg.get('port')} already in use?)"

    def stop(self):
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout=6)
        self.error = ""

    def restart(self):
        self.stop()
        time.sleep(0.3)
        self.start()
