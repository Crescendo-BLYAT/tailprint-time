"""The server's side of jobs that don't just print and finish:

* held jobs ("print when I'm there"): kept until their sender scans the QR code on the printer;
* two-sided by hand: the back side is kept until the sender has turned the stack over;
* every job's id and fate, so a job sent twice prints once, and the sender can be told when it's ready.

Files wait in data_dir()/waiting/<id>/ and are deleted when printed, cancelled or after KEEP_HOURS."""
import base64
import hashlib
import hmac
import json
import logging
import os
import platform
import re
import secrets
import shutil
import tempfile
import threading
import time
import urllib.parse
from dataclasses import asdict
from pathlib import Path

from . import flip, printers, printing
from .paths import data_dir

log = logging.getLogger("tailprint.waiting")

KEEP_HOURS = 24          # a held job or a back side nobody comes for is deleted after this
REMEMBER_DAYS = 3        # how long a job id is remembered, so a late retry can't print it again
MAX_WAITING = 50
CHECK_EVERY = 3          # seconds between questions to the print system about one job
_ID = re.compile(r"[A-Za-z0-9-]{8,40}")


class Refused(Exception):
    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status = status


def owner_of(token: str) -> str:
    """Which device a job belongs to, without keeping its token."""
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def new_id(wanted: str = "") -> str:
    return wanted if wanted and _ID.fullmatch(wanted) else secrets.token_hex(8)


# ---------- the QR code on the printer ----------
def _key() -> bytes:
    path = data_dir() / "release.key"
    try:
        return path.read_bytes()
    except FileNotFoundError:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(secrets.token_bytes(32))
        return path.read_bytes()


def release_code(printer: str) -> str:
    """Eight letters and digits for this printer. They are not a token: without a paired device they do
    nothing, and they only let out jobs that the same device sent."""
    digest = hmac.new(_key(), printer.encode(), hashlib.sha256).digest()
    return base64.b32encode(digest).decode()[:8]


def clean_code(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def release_link(printer: str) -> str:
    return "tailprint://release?" + urllib.parse.urlencode(
        {"printer": printer, "code": release_code(printer), "name": platform.node()})


class Store:
    def __init__(self):
        self._lock = threading.RLock()
        self._busy = set()          # ids being printed right now
        self.root = data_dir() / "waiting"
        self.path = data_dir() / "job_records.json"
        try:
            self.records = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.records = {}
        self.sweep()

    # ---------- records: one per job id ----------
    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.records), encoding="utf-8")
        os.replace(tmp, self.path)

    def update(self, job_id: str, **fields):
        with self._lock:
            self.records.setdefault(job_id, {"t": time.time()}).update(fields)
            self._save()

    def record(self, job_id: str, owner: str) -> dict:
        with self._lock:
            r = self.records.get(job_id)
            if not r or r.get("owner") != owner:
                raise Refused(404, "No such job")
            return dict(r)

    def begin(self, job_id: str, owner: str):
        """-> (id to use, None) for a new job, or (id, the earlier answer) if it was already handled."""
        with self._lock:
            old = self.records.get(job_id)
            if old and old.get("owner") != owner:
                job_id, old = new_id(), None
            if job_id in self._busy:
                raise Refused(409, "Still working on this job. Try again in a moment")
            if old:
                if old.get("result"):
                    return job_id, dict(old["result"])
                # it started and never finished (the server stopped): printing again could double it
                return job_id, {"status": "sent", "id": job_id, "file": old.get("file", ""),
                                "printer": old.get("printer", ""),
                                "warning": "The server stopped while handling this job. Check the printer before "
                                           "sending it again."}
            self._busy.add(job_id)
            self.update(job_id, owner=owner, state="printing", t=time.time())
            return job_id, None

    def end(self, job_id: str, result: dict = None):
        """Without a result the job failed before anything printed, so it may be sent again."""
        with self._lock:
            self._busy.discard(job_id)
            if result is None:
                self.records.pop(job_id, None)
                self._save()
            else:
                self.update(job_id, result=result)

    # ---------- what is waiting ----------
    def _meta(self, folder: Path) -> dict:
        return json.loads((folder / "job.json").read_text(encoding="utf-8"))

    def reword(self, job_id: str, instructions: str):
        """Changes what a waiting job tells its sender to do."""
        with self._lock:
            path = self.root / job_id / "job.json"
            meta = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**meta, "instructions": instructions}), encoding="utf-8")

    def keep(self, job_id: str, owner: str, src: Path, opts, name: str, stage: str, **extra) -> float:
        """`stage`: "held" (waits for the QR) or "flip" (waits for Continue). -> when it expires."""
        with self._lock:
            if len(self.waiting()) >= MAX_WAITING:
                raise Refused(429, "Too many jobs are waiting on the server. Print or cancel some first")
            folder = self.root / job_id
            folder.mkdir(parents=True, exist_ok=True)
            doc = folder / f"tp-{job_id}{'-back' if stage == 'flip' else ''}{src.suffix.lower()}"
            shutil.copyfile(src, doc)
            now = time.time()
            meta = {"id": job_id, "owner": owner, "file": name, "doc": doc.name, "stage": stage,
                    "printer": opts.printer, "created": now, "expires": now + KEEP_HOURS * 3600,
                    "opts": asdict(opts), **extra}
            (folder / "job.json").write_text(json.dumps(meta), encoding="utf-8")
            return meta["expires"]

    def waiting(self, owner: str = None) -> list:
        with self._lock:
            out = []
            for folder in self.root.glob("*"):
                try:
                    meta = self._meta(folder)
                except (OSError, ValueError):
                    continue
                if owner is None or meta["owner"] == owner:
                    out.append(meta)
            return sorted(out, key=lambda m: m["created"])

    def claim(self, job_id: str, owner: str, stage: str):
        """Takes a waiting job for printing: nobody else can print or cancel it until done() or put_back()."""
        with self._lock:
            self.sweep()
            meta = next((m for m in self.waiting(owner) if m["id"] == job_id and m["stage"] == stage), None)
            if meta is None:
                raise Refused(404, "That job isn't waiting any more (printed, cancelled or expired)")
            if job_id in self._busy:
                raise Refused(409, "That job is already being printed")
            self._busy.add(job_id)
            return meta, self.root / job_id / meta["doc"]

    def done(self, job_id: str, doc: Path):
        """The claimed document is printed. The folder goes unless it now holds the next stage."""
        with self._lock:
            self._busy.discard(job_id)
            folder = self.root / job_id
            try:
                if self._meta(folder)["doc"] == doc.name:
                    shutil.rmtree(folder, ignore_errors=True)
                else:
                    doc.unlink(missing_ok=True)
            except (OSError, ValueError):
                shutil.rmtree(folder, ignore_errors=True)

    def put_back(self, job_id: str):
        with self._lock:
            self._busy.discard(job_id)

    def cancel(self, job_id: str, owner: str):
        with self._lock:
            if job_id in self._busy:
                raise Refused(409, "That job is being printed right now")
            if not any(m["id"] == job_id for m in self.waiting(owner)):
                raise Refused(404, "That job isn't waiting any more")
            shutil.rmtree(self.root / job_id, ignore_errors=True)
            self.update(job_id, state="cancelled")

    def sweep(self):
        with self._lock:
            now = time.time()
            for meta in self.waiting():
                if meta["expires"] < now and meta["id"] not in self._busy:
                    shutil.rmtree(self.root / meta["id"], ignore_errors=True)
                    if meta["id"] in self.records:
                        self.records[meta["id"]]["state"] = "expired"
            alive = {m["id"] for m in self.waiting()} | self._busy
            old = [k for k, r in self.records.items() if now - r.get("t", 0) > REMEMBER_DAYS * 86400 and k not in alive]
            for k in old:
                del self.records[k]
            if self.path.exists() or self.records:
                self._save()

    # ---------- printing ----------
    def send(self, cfg, job_id: str, owner: str, src: Path, opts, name: str) -> dict:
        """Prints `src` now; for two-sided by hand only the fronts, keeping the backs. -> the reply."""
        result = {"status": "sent", "id": job_id, "file": name, "printer": opts.printer}
        note = ""
        with tempfile.TemporaryDirectory(prefix="tailprint_flip_") as t:
            reverse = opts.printer in (cfg.get("flip_reverse") or [])
            parts = flip.split(src, Path(t), opts, job_id, reverse) if opts.by_hand else None
            if parts:
                front, back, one, sheets, edge = parts
                expires = self.keep(job_id, owner, back, one, name, "flip",
                                    instructions=flip.instructions(edge, reverse))
                try:
                    note = printing.print_file(front, one) or ""
                except Exception:
                    shutil.rmtree(self.root / job_id, ignore_errors=True)
                    raise
                result.update(status="flip", sheets=sheets, expires=expires,
                              instructions=flip.instructions(edge, reverse))
                spooled = one.spooled
            else:
                if opts.by_hand:
                    opts.duplex = ""     # one page: nothing to turn over
                note = printing.print_file(src, opts) or ""
                spooled = opts.spooled
        if opts.nup > 1 or opts.skip_blank:  # an app that gets no answer here knows its server is too old for this
            result["sheets_saved"] = opts.saved
        problem = printers.problem(opts.printer)
        if problem:  # the job is queued, so it's not an error: a retry would print it twice
            if result["status"] == "sent":
                result["status"] = "queued"
            note = (f"Not printed yet: {opts.printer} {problem}. "
                    f"The job is waiting on the server and should print once that's fixed. {note}").strip()
        if note:
            result["warning"] = note
            if result["status"] == "flip":   # every app shows the steps, so the warning goes where they are
                result["instructions"] = f"⚠ {note}\n{result['instructions']}"
                self.reword(job_id, result["instructions"])
        # the front pass of a two-sided job isn't "your print is ready"
        self.update(job_id, owner=owner, state="flip" if result["status"] == "flip" else "printing",
                    file=name, printer=opts.printer, tag=f"tp-{job_id}", spooled=spooled, checked=0)
        return result

    def state(self, job_id: str, owner: str) -> dict:
        """What the sender is told about a job. Asks the print system while it is still printing."""
        self.sweep()
        r = self.record(job_id, owner)
        if r.get("state") in ("printing", "problem") and r.get("tag") and time.time() - r.get("checked", 0) >= CHECK_EVERY:
            try:
                state, wrong = printers.job_state(r["printer"], r["tag"], r.get("spooled", []))
                self.update(job_id, state=state, message=wrong, checked=time.time())
                r.update(state=state, message=wrong)
            except Exception:
                log.debug("couldn't ask about job %s", job_id, exc_info=True)
        return {"id": job_id, "state": r.get("state", ""), "message": r.get("message", ""),
                "file": r.get("file", ""), "printer": r.get("printer", "")}


def public(meta: dict) -> dict:
    """A waiting job as its sender sees it."""
    out = {k: meta[k] for k in ("id", "file", "printer", "stage", "created", "expires")}
    if meta.get("instructions"):
        out["instructions"] = meta["instructions"]
    return out


def options(meta: dict):
    return printing.Options(**{**meta["opts"], "spooled": []})
