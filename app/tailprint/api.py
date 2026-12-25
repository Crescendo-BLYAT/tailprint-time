import datetime
import logging
import platform
import shutil
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from . import devices, guests, netutil, papersaver, printers, printing, webprint
from .jobs import Job

log = logging.getLogger("tailprint.api")


def create_app(cfg, jobs, on_job=lambda job: None) -> FastAPI:
    app = FastAPI(title="TailPrint", docs_url=None, redoc_url=None, openapi_url=None)

    throttle = guests.Throttle()

    def refuse(status, text):
        return JSONResponse({"detail": text}, status_code=status)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        """Everything here runs before the upload is read, so a stranger can't fill the disk."""
        host = request.client.host if request.client else ""
        token = request.headers.get("x-token")
        owner = devices.valid(token)
        guest = None if owner else guests.find(token)
        if token and not owner and guest is None:
            if throttle.blocked(host):
                return refuse(429, "Too many wrong tokens. Wait a few minutes and try again")
            throttle.fail(host)
        if not netutil.allowed(host, cfg.get("allow_lan")) and not lan_guest(request, host, guest):
            return refuse(403, "Only Tailscale devices are allowed")
        if guest and not guest.lan and not netutil.allowed(host, False):
            return refuse(403, "This guest pass only works over Tailscale")
        if owner:  # only after the network checks: a refused request must not claim the pairing code
            try:
                devices.seen(token, host, request.headers.get("user-agent", ""))
            except OSError:
                log.exception("couldn't update the device list")
        if request.method == "POST" and not owner:
            if guest is None:
                return refuse(401, "Wrong token, or the guest pass has ended")
            length = request.headers.get("content-length", "")
            if not length.isdigit() or int(length) > guests.MAX_BYTES + 64 * 1024:  # file + form fields
                return refuse(413, f"Guests can print files up to {guests.MAX_BYTES // (1024 * 1024)} MB")
        return await call_next(request)

    def lan_guest(request, host, guest):
        """A guest pass may open home Wi-Fi to its holder only: the web page, and requests with its token."""
        if not guests.is_home_network(host):
            return False
        if webprint.is_page(request.method, request.url.path):
            return guests.lan_open()
        return bool(guest and guest.lan)

    def auth(token):
        """None for the owner's token, the pass for a guest's."""
        if devices.valid(token):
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
            raise HTTPException(500, "Couldn't list printers" if guest else f"Couldn't list printers: {e}")
        return {"printers": names, "default": default}

    @app.post("/print")
    def print_job(request: Request, file: UploadFile = File(...), printer: str = Form(""),
                  copies: int = Form(1), duplex: str = Form(""), mono: bool = Form(False),
                  paper: str = Form(""), pages: str = Form(""), orientation: str = Form(""),
                  nup: int = Form(1), skip_blank: bool = Form(False),
                  x_token: str = Header(None)):
        guest = auth(x_token)
        name = "".join(c for c in Path(file.filename or "job").name if c.isprintable())[-120:] or "job"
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
            if not guests.content_matches(file.file, ext):
                record(False, printer, "Content doesn't match the file type")
                raise HTTPException(415, f"This doesn't look like a real {ext} file")
            copies = max(1, min(copies, guests.MAX_COPIES))
        if nup not in papersaver.PER_SHEET:
            record(False, printer, "Bad pages per sheet")
            raise HTTPException(400, "Pages per sheet must be 1, 2 or 4")
        names, default = shared_printers(guest)
        target = printer or default
        if target not in names:
            record(False, target, "Printer not available")
            raise HTTPException(400, f"Printer '{target}' isn't available on this PC")
        opts = printing.Options(printer=target, copies=copies, duplex=duplex, mono=mono, paper=paper,
                                pages=pages, orientation=orientation, scale=cfg.get("scale"), nup=nup, skip_blank=skip_blank)
        if guest and not guests.change_jobs(guest.id, -1):  # taken first, so parallel uploads can't overspend
            raise HTTPException(401, "The guest pass has ended")
        sent = False
        try:
            with tempfile.TemporaryDirectory(prefix="tailprint_in_") as t:
                src = Path(t) / f"job{ext}"
                with src.open("wb") as f:
                    shutil.copyfileobj(file.file, f)
                note = printing.print_file(src, opts) or ""
            sent = True
        except Exception as e:
            if not isinstance(e, printing.PrintError):
                log.exception("print failed")
            record(False, target, str(e))
            # a guest doesn't get to read the server's error details
            raise HTTPException(500, "The server couldn't print this file" if guest else str(e))
        finally:
            if guest and not sent:  # nothing printed: the guest keeps that print
                guests.change_jobs(guest.id, 1)
        result = {"status": "sent", "file": name, "printer": target}
        if nup > 1 or skip_blank:  # an app that gets no answer here knows its server is too old for this
            result["sheets_saved"] = opts.saved
        problem = printers.problem(target)
        if problem:  # the job is queued, so it's not an error: a retry would print it twice
            result["status"] = "queued"
            note = (f"Not printed yet: {target} {problem}. "
                    f"The job is waiting on the server and should print once that's fixed. {note}").strip()
        if note:
            result["warning"] = note
        record(True, target, result.get("warning", ""))
        return result

    return app
