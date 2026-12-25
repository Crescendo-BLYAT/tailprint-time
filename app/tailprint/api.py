import datetime
import logging
import platform
import secrets
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from . import guests, netutil, printers, printing, webprint
from .jobs import Job

log = logging.getLogger("tailprint.api")


def create_app(cfg, jobs, on_job=lambda job: None) -> FastAPI:
    app = FastAPI(title="TailPrint", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def ip_guard(request: Request, call_next):
        host = request.client.host if request.client else ""
        if not netutil.allowed(host, cfg.get("allow_lan")) and not lan_guest(request, host):
            return JSONResponse({"detail": "Only Tailscale devices are allowed"}, status_code=403)
        return await call_next(request)

    def lan_guest(request, host):
        """A guest pass may open home Wi-Fi to its holder only: the web page, and requests with its token."""
        if not guests.is_home_network(host):
            return False
        if webprint.is_page(request.method, request.url.path):
            return guests.lan_open()
        g = guests.find(request.headers.get("x-token"))
        return bool(g and g.lan)

    def is_owner(token):
        return bool(token) and secrets.compare_digest(token.encode(), cfg.get("token").encode())

    def auth(token):
        """None for the owner's token, the pass for a guest's."""
        if is_owner(token):
            return None
        guest = guests.find(token)
        if guest is None:
            raise HTTPException(401, "Wrong token, or the guest pass has ended")
        return guest

    def shared_printers(guest):
        """-> (names with the default first, default). A guest only ever sees one."""
        enabled = [p.name for p in printers.enabled_printers(cfg)]
        default = printers.default_printer_name(cfg)
        if guest:
            default = guest.printer or default
            return [n for n in enabled if n == default], default
        if default in enabled:
            enabled.remove(default)
            enabled.insert(0, default)
        return enabled, default

    webprint.register(app)

    @app.get("/session")
    def session(x_token: str = Header(None)):
        guest = auth(x_token)
        info = {"server": platform.node(), "guest": bool(guest), "types": sorted(printing.SUPPORTED),
                "max_copies": 99}
        if guest:
            info.update(name=guest.name, jobs_left=guest.jobs_left, time_left=guest.time_left(),
                        types=list(guests.TYPES), max_copies=guests.MAX_COPIES, max_bytes=guests.MAX_BYTES)
        return info

    @app.get("/printers")
    def get_printers(x_token: str = Header(None)):
        guest = auth(x_token)
        try:
            names, default = shared_printers(guest)
        except Exception as e:
            raise HTTPException(500, f"Couldn't list printers: {e}")
        return {"printers": names, "default": default}

    @app.post("/print")
    def print_job(request: Request, file: UploadFile = File(...), printer: str = Form(""),
                  copies: int = Form(1), duplex: str = Form(""), mono: bool = Form(False),
                  paper: str = Form(""), pages: str = Form(""), orientation: str = Form(""),
                  x_token: str = Header(None)):
        guest = auth(x_token)
        name = Path(file.filename or "job").name
        ext = Path(name).suffix.lower()
        client = request.client.host if request.client else ""

        def record(ok, printer_name, msg=""):
            label = f"{name} (guest: {guest.name})" if guest else name
            job = Job(datetime.datetime.now().strftime("%d %b %H:%M:%S"), label, printer_name, copies, ok, msg, client)
            jobs.add(job)
            try:
                on_job(job)
            except Exception:
                pass

        if ext not in printing.SUPPORTED:
            record(False, printer, f"Unsupported file type {ext or '(none)'}")
            raise HTTPException(415, f"Can't print '{ext or name}' files")
        if guest:
            if ext not in guests.TYPES:
                record(False, printer, "Not allowed for guests")
                raise HTTPException(415, "Guests can print PDFs, pictures and text files")
            if file.size is None or file.size > guests.MAX_BYTES:
                record(False, printer, "Too big for a guest")
                raise HTTPException(413, f"Guests can print files up to {guests.MAX_BYTES // (1024 * 1024)} MB")
            copies = max(1, min(copies, guests.MAX_COPIES))
        names, default = shared_printers(guest)
        target = printer or default
        if target not in names:
            record(False, target, "Printer not available")
            raise HTTPException(400, f"Printer '{target}' isn't available on this PC")
        opts = printing.Options(printer=target, copies=copies, duplex=duplex, mono=mono, paper=paper,
                                pages=pages, orientation=orientation, scale=cfg.get("scale"))
        if guest and not guests.change_jobs(guest.id, -1):  # taken first, so parallel uploads can't overspend
            raise HTTPException(401, "The guest pass has ended")
        sent = False
        try:
            with tempfile.TemporaryDirectory(prefix="tailprint_in_") as t:
                src = Path(t) / f"job{ext}"
                with src.open("wb") as f:
                    shutil.copyfileobj(file.file, f)
                printing.print_file(src, opts)
            sent = True
        except printing.PrintError as e:
            record(False, target, str(e))
            raise HTTPException(500, str(e))
        except Exception as e:
            log.exception("print failed")
            record(False, target, str(e))
            raise HTTPException(500, str(e))
        finally:
            if guest and not sent:  # nothing printed: the guest keeps that print
                guests.change_jobs(guest.id, 1)
        result = {"status": "sent", "file": name, "printer": target}
        problem = printers.problem(target)
        if problem:  # the job is queued, so it's not an error: a retry would print it twice
            result["status"] = "queued"
            result["warning"] = (f"Not printed yet: {target} {problem}. "
                                 "The job is waiting on the server and should print once that's fixed.")
        record(True, target, result.get("warning", ""))
        return result

    return app
