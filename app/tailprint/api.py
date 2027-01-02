import asyncio
import datetime
import json
import logging
import platform
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from . import devices, guests, netutil, papersaver, printers, printing, updates, waiting, webprint
from .jobs import Job

log = logging.getLogger("tailprint.api")
BEAT = 10      # seconds between the "still here" lines sent to connected apps


def create_app(cfg, jobs, on_job=lambda job: None) -> FastAPI:
    app = FastAPI(title="TailPrint", docs_url=None, redoc_url=None, openapi_url=None)

    app.state.closing = threading.Event()     # set when the server stops, so the open streams end
    throttle = guests.Throttle()
    store = waiting.Store()
    codes = guests.Throttle()      # wrong release codes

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
        lan_ok = bool(cfg.get("allow_lan") or cfg.get("tailscale_gateway"))
        if not netutil.allowed(host, lan_ok) and not lan_guest(request, host, guest):
            return refuse(403, "Only Tailscale devices are allowed")
        if guest and not guest.lan and not netutil.allowed(host, bool(cfg.get("tailscale_gateway"))):
            return refuse(403, "This guest pass only works over Tailscale")
        if owner:  # only after the network checks: a refused request must not claim the pairing code
            try:
                devices.seen(token, host, request.headers.get("user-agent", ""))
            except OSError:
                log.exception("couldn't update the device list")
        if request.method in ("POST", "DELETE") and not owner:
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

    @app.get("/prove")
    def prove(id: str = "", nonce: str = ""):
        """Asked by an app before it sends its token to the local address: see devices.prove."""
        answer = devices.prove(id[:64], nonce[:64]) if nonce else ""
        if not answer:
            raise HTTPException(401, "Wrong token")
        return {"proof": answer}

    @app.exception_handler(waiting.Refused)
    def refused(request: Request, e: waiting.Refused):
        return refuse(e.status, str(e))

    def mine(token) -> str:
        """Held jobs and two-sided by hand are for paired devices, not guests."""
        if auth(token) is not None:
            raise HTTPException(403, "Guests can't do that")
        return waiting.owner_of(token)

    def log_job(printer, label, copies, ok, msg, client, kind=""):
        job = Job(datetime.datetime.now().strftime("%d %b %H:%M:%S"), label, printer, copies, ok, msg, client, kind)
        jobs.add(job)
        try:
            on_job(job)
        except Exception:
            pass

    @app.get("/session")
    def session(x_token: str = Header(None)):
        guest = auth(x_token)
        info = {"server": platform.node(), "guest": bool(guest), "types": sorted(printing.SUPPORTED),
                "max_copies": 99,
                "features": [] if guest else ["once", "hold", "flip", "status"]}
        if guest:
            info.update(name=guest.name, jobs_left=guest.jobs_left, time_left=guest.time_left(),
                        types=list(guests.TYPES), max_copies=guests.MAX_COPIES, max_bytes=guests.MAX_BYTES)
        return info

    @app.get("/events")
    async def events(x_token: str = Header(None)):
        """A paired app keeps this open while it is on screen. A line every BEAT seconds tells it the server is
        still there (and the newest release); when the lines stop, or it can connect again, it looks."""
        mine(x_token)

        async def beats():
            while not app.state.closing.is_set() and devices.valid(x_token):
                yield json.dumps({"latest": updates.latest()}) + "\n"
                waited = 0.0
                while waited < BEAT and not app.state.closing.is_set():
                    await asyncio.sleep(0.2)
                    waited += 0.2

        return StreamingResponse(beats(), media_type="application/x-ndjson")

    @app.get("/printers")
    def get_printers(x_token: str = Header(None)):
        guest = auth(x_token)
        try:
            names, default = shared_printers(guest)
        except Exception as e:
            raise HTTPException(500, "Couldn't list printers" if guest else f"Couldn't list printers: {e}")
        reply = {"printers": names, "default": default}
        ip = "" if guest else netutil.lan_ip()
        if ip:
            reply["local"] = f"{ip}:{cfg.get('port')}"   # so paired apps keep up when the address changes
        if updates.latest():
            reply["latest"] = updates.latest()     # every app that connects hears of a new release
        return reply

    @app.post("/print")
    def print_job(request: Request, file: UploadFile = File(...), printer: str = Form(""),
                  copies: int = Form(1), duplex: str = Form(""), mono: bool = Form(False),
                  paper: str = Form(""), pages: str = Form(""), orientation: str = Form(""),
                  job_id: str = Form(""), hold: bool = Form(False), by_hand: bool = Form(False),
                  nup: int = Form(1), skip_blank: bool = Form(False),
                  x_token: str = Header(None)):
        guest = auth(x_token)
        name = "".join(c for c in Path(file.filename or "job").name if c.isprintable())[-120:] or "job"
        ext = Path(name).suffix.lower()
        client = request.client.host if request.client else ""

        def record(ok, printer_name, msg="", kind=""):
            label = f"{name} (guest: {guest.name})" if guest else name
            if kind == "held":
                label = "A held document"      # the point of holding it is that nobody else sees it
            log_job(printer_name, label, copies, ok, msg, client, kind)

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
                                pages=pages, orientation=orientation, scale=cfg.get("scale"), nup=nup,
                                skip_blank=skip_blank, by_hand=by_hand and duplex in ("long", "short"))
        if guest and (hold or by_hand):
            record(False, target, "Not allowed for guests")
            raise HTTPException(403, "Guests can't hold jobs or print two-sided by hand")
        owner = waiting.owner_of(x_token)
        job_id, earlier = store.begin(waiting.new_id(job_id), owner)
        if earlier is not None:        # sent again after a lost connection: don't print it twice
            return earlier
        result = None
        try:
            if guest and not guests.change_jobs(guest.id, -1):  # taken first, so parallel uploads can't overspend
                raise HTTPException(401, "The guest pass has ended")
            try:
                with tempfile.TemporaryDirectory(prefix="tailprint_in_") as t:
                    src = Path(t) / f"tp-{job_id}{ext}"
                    with src.open("wb") as f:
                        shutil.copyfileobj(file.file, f)
                    if hold:
                        expires = store.keep(job_id, owner, src, opts, name, "held")
                        store.update(job_id, owner=owner, state="held", file=name, printer=target)
                        result = {"status": "held", "id": job_id, "file": name, "printer": target,
                                  "expires": expires}
                        if nup > 1 or skip_blank:      # counted when it prints
                            result["sheets_saved"] = 0
                    else:
                        result = store.send(cfg, job_id, owner, src, opts, name)
            except waiting.Refused:
                raise
            except Exception as e:
                if not isinstance(e, printing.PrintError):
                    log.exception("print failed")
                record(False, target, str(e))
                # a guest doesn't get to read the server's error details
                raise HTTPException(500, "The server couldn't print this file" if guest else str(e))
            finally:
                if guest and result is None:  # nothing printed: the guest keeps that print
                    guests.change_jobs(guest.id, 1)
        finally:
            store.end(job_id, result)
        if result["status"] == "held":
            record(True, target, "Held until its sender scans the QR code on the printer", "held")
        else:
            record(True, target, result.get("warning", ""))
        return result

    @app.get("/jobs/{job_id}")
    def job_state(job_id: str, x_token: str = Header(None)):
        return store.state(job_id, mine(x_token))

    @app.get("/waiting")
    def waiting_jobs(x_token: str = Header(None)):
        owner = mine(x_token)
        store.sweep()
        return {"jobs": [waiting.public(m) for m in store.waiting(owner)]}

    def print_waiting(job_id, owner, stage, client):
        """Prints a held job, or the back side of a two-sided one."""
        meta, doc = store.claim(job_id, owner, stage)
        printed = False
        try:
            opts = waiting.options(meta)
            names, _ = shared_printers(None)
            if opts.printer not in names:
                raise HTTPException(400, f"Printer '{opts.printer}' isn't available on this PC any more")
            try:
                result = store.send(cfg, job_id, owner, doc, opts, meta["file"])
            except waiting.Refused:
                raise
            except Exception as e:
                if not isinstance(e, printing.PrintError):
                    log.exception("print failed")
                log_job(opts.printer, meta["file"], opts.copies, False, str(e), client)
                raise HTTPException(500, str(e))
            printed = True
        finally:
            if printed:
                store.done(job_id, doc)
            else:
                store.put_back(job_id)
        log_job(opts.printer, meta["file"] + (" (back side)" if stage == "flip" else ""), opts.copies, True,
                result.get("warning", ""), client)
        return result

    @app.post("/waiting/release")
    def release(request: Request, code: str = Form(...), x_token: str = Header(None)):
        owner = mine(x_token)
        client = request.client.host if request.client else ""
        if codes.blocked(client):
            raise HTTPException(429, "Too many wrong codes. Wait a few minutes and try again")
        names, _ = shared_printers(None)
        code = waiting.clean_code(code)
        printer = next((n for n in names if secrets.compare_digest(waiting.release_code(n), code)), None)
        if printer is None:
            codes.fail(client)
            raise HTTPException(404, "That code isn't for a printer on this server")
        held = [m for m in store.waiting(owner) if m["stage"] == "held" and m["printer"] == printer]
        return {"printer": printer, "jobs": [print_waiting(m["id"], owner, "held", client) for m in held]}

    @app.post("/waiting/{job_id}/continue")
    def flip_continue(request: Request, job_id: str, x_token: str = Header(None)):
        owner = mine(x_token)
        return print_waiting(job_id, owner, "flip", request.client.host if request.client else "")

    @app.delete("/waiting/{job_id}")
    def cancel(job_id: str, x_token: str = Header(None)):
        store.cancel(job_id, mine(x_token))
        return {"status": "cancelled"}

    return app
