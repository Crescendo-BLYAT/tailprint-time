import datetime
import logging
import secrets
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from . import netutil, printers, printing
from .jobs import Job

log = logging.getLogger("tailprint.api")


def create_app(cfg, jobs, on_job=lambda job: None) -> FastAPI:
    app = FastAPI(title="TailPrint", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def ip_guard(request: Request, call_next):
        host = request.client.host if request.client else ""
        if not netutil.allowed(host, cfg.get("allow_lan")):
            return JSONResponse({"detail": "Only Tailscale devices are allowed"}, status_code=403)
        return await call_next(request)

    def auth(token):
        if not token or not secrets.compare_digest(token, cfg.get("token")):
            raise HTTPException(401, "Wrong token")

    @app.get("/printers")
    def get_printers(x_token: str = Header(None)):
        auth(x_token)
        try:
            enabled = printers.enabled_printers(cfg)
        except Exception as e:
            raise HTTPException(500, f"Couldn't list printers: {e}")
        default = printers.default_printer_name(cfg)
        names = [p.name for p in enabled]
        if default in names:  # default first
            names.remove(default)
            names.insert(0, default)
        return {"printers": names, "default": default}

    @app.post("/print")
    def print_job(request: Request, file: UploadFile = File(...), printer: str = Form(""),
                  copies: int = Form(1), duplex: str = Form(""), mono: bool = Form(False),
                  paper: str = Form(""), pages: str = Form(""), orientation: str = Form(""),
                  x_token: str = Header(None)):
        auth(x_token)
        name = Path(file.filename or "job").name
        ext = Path(name).suffix.lower()
        client = request.client.host if request.client else ""

        def record(ok, printer_name, msg=""):
            job = Job(datetime.datetime.now().strftime("%d %b %H:%M:%S"), name, printer_name, copies, ok, msg, client)
            jobs.add(job)
            try:
                on_job(job)
            except Exception:
                pass

        if ext not in printing.SUPPORTED:
            record(False, printer, f"Unsupported file type {ext or '(none)'}")
            raise HTTPException(415, f"Can't print '{ext or name}' files")
        enabled = [p.name for p in printers.enabled_printers(cfg)]
        target = printer or printers.default_printer_name(cfg)
        if target not in enabled:
            record(False, target, "Printer not available")
            raise HTTPException(400, f"Printer '{target}' isn't available on this PC")
        opts = printing.Options(printer=target, copies=copies, duplex=duplex, mono=mono, paper=paper,
                                pages=pages, orientation=orientation, scale=cfg.get("scale"))
        try:
            with tempfile.TemporaryDirectory(prefix="tailprint_in_") as t:
                src = Path(t) / f"job{ext}"
                with src.open("wb") as f:
                    shutil.copyfileobj(file.file, f)
                printing.print_file(src, opts)
        except printing.PrintError as e:
            record(False, target, str(e))
            raise HTTPException(500, str(e))
        except Exception as e:
            log.exception("print failed")
            record(False, target, str(e))
            raise HTTPException(500, str(e))
        result = {"status": "sent", "file": name, "printer": target}
        problem = printers.problem(target)
        if problem:  # the job is queued, so it's not an error: a retry would print it twice
            result["status"] = "queued"
            result["warning"] = (f"Not printed yet: {target} {problem}. "
                                 "The job is waiting on the server and should print once that's fixed.")
        record(True, target, result.get("warning", ""))
        return result

    return app
