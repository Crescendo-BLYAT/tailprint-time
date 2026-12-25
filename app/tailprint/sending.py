"""What the client apps do around a print job: keep it while the server is off, send it later without
printing it twice, and tell the sender when it's ready (or what's wrong with the printer).

outbox/<id>/  a job that couldn't be sent yet (its file and settings)
tracking.json jobs that were sent and are being followed until the printer is done with them

The helper in the Windows tray and the open client window both call tick()."""
import json
import os
import secrets
import shutil
import time
from contextlib import contextmanager
from pathlib import Path

from . import client as cl
from .client_activity import ActivityLog
from .paths import data_dir

KEEP_DAYS = 3            # a job that can't be sent for this long is given up
FOLLOW_MINUTES = 30      # how long the sender waits to hear that a job is ready
STALE_CLAIM = 900        # seconds after which another program's claim on a job is ignored


def outbox_dir() -> Path:
    d = data_dir() / "outbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


@contextmanager
def _locked(name: str):
    """One program at a time (the tray helper and the window share these files)."""
    with open(data_dir() / name, "a+") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path: Path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


# ---------- sending ----------
def send(server: cl.Server, path, printer="", copies=1, duplex="", mono=False, paper="", pages="",
         orientation="", hold=False, nup=1, skip_blank=False) -> dict:
    """Sends one file. If the server can't be reached it is kept and the reply's status is "waiting"."""
    path = Path(path)
    if not path.is_file():
        raise cl.ClientError(f"File not found: {path}")
    job_id = secrets.token_hex(8)
    opts = dict(printer=printer, copies=copies, duplex=duplex, mono=mono, paper=paper, pages=pages,
                orientation=orientation, hold=hold, nup=nup, skip_blank=skip_blank)
    try:
        reply = _deliver(server, path, job_id, opts)
    except cl.Unreachable as e:
        keep(server.name, path, job_id, opts, str(e), e.maybe_sent)
        return {"status": "waiting", "id": job_id, "server": server.name,
                "warning": f"{server.name} can't be reached. The job is saved here and goes out when it's back."}
    follow(server.name, reply)
    return reply


def _deliver(server, path, job_id, opts, maybe_sent=False) -> dict:
    wanted = {"hold"} if opts["hold"] else set()
    if opts["duplex"].startswith("hand-"):
        wanted.add("flip")
    known = cl.features(server)
    if wanted - known:      # an older server would ignore the switch and print at once
        raise cl.ClientError(f"Update TailPrint Time on {server.name} first: it can't "
                             + ("hold jobs" if "hold" in wanted - known else "print two-sided by hand") + " yet")
    if maybe_sent and "once" not in known:
        raise cl.ClientError(f"The connection to {server.name} broke while sending. Check the printer, then "
                             "send it again if it didn't print")
    return cl.print_file(server, path, job_id=job_id, **opts)


def keep(server_name: str, path: Path, job_id: str, opts: dict, why: str, maybe_sent: bool):
    folder = outbox_dir() / job_id
    folder.mkdir(parents=True)
    copy = folder / path.name
    shutil.copyfile(path, copy)
    _write(folder / "job.json", {"id": job_id, "server": server_name, "file": path.name, "opts": opts,
                                 "created": time.time(), "why": why, "maybe_sent": maybe_sent, "error": ""})


def outbox() -> list:
    jobs = [_read(f / "job.json", None) for f in outbox_dir().glob("*")]
    return sorted((j for j in jobs if j), key=lambda j: j["created"])


def drop(job_id: str):
    shutil.rmtree(outbox_dir() / Path(job_id).name, ignore_errors=True)


@contextmanager
def _claim(folder: Path):
    """Yields False if another program is sending this job right now."""
    mark = folder / "sending"
    try:
        if time.time() - mark.stat().st_mtime > STALE_CLAIM:
            mark.unlink()
    except OSError:
        pass
    try:
        os.close(os.open(mark, os.O_CREAT | os.O_EXCL))
    except OSError:
        yield False
        return
    try:
        yield True
    finally:
        mark.unlink(missing_ok=True)


def flush(cfg: cl.ClientConfig) -> list:
    """Tries to send what is waiting. -> [(title, message, ok)] worth telling the sender."""
    events = []
    for job in outbox():
        folder = outbox_dir() / job["id"]
        if time.time() - job["created"] > KEEP_DAYS * 86400:
            drop(job["id"])
            events.append(("Not printed", f"{job['file']} waited {KEEP_DAYS} days for {job['server']} and was "
                                          "removed. Send it again when the server is on.", False))
            continue
        if job["error"]:
            continue        # needs the sender: it stays on the Waiting page
        with _claim(folder) as ours:
            if not ours or not (folder / "job.json").exists():
                continue
            try:
                server = cfg.find(job["server"])
                reply = _deliver(server, folder / job["file"], job["id"], job["opts"], job["maybe_sent"])
            except cl.Unreachable as e:
                if e.maybe_sent and not job["maybe_sent"]:
                    _write(folder / "job.json", {**job, "maybe_sent": True})
                continue
            except cl.ClientError as e:
                if "409" in str(e) or "Still working" in str(e):
                    continue
                _write(folder / "job.json", {**job, "error": str(e)})
                events.append(("Not printed", f"{job['file']}: {e}", False))
                continue
            follow(server.name, reply)
            events.append(_sent_event(server.name, reply))
        drop(job["id"])
    return events


def _sent_event(server_name: str, reply: dict):
    name = reply.get("file", "Your file")
    if reply.get("status") == "held":
        return ("Held on the server", f"{name} comes out when you scan the QR code on the printer.", True)
    if reply.get("status") == "flip":
        return ("Turn the paper over", f"{name}: {reply.get('instructions', '')}", True)
    if reply.get("warning"):
        return ("Check the printer", reply["warning"], False)
    return ("Sent ✔", f"{name} is on its way to {reply.get('printer') or server_name}.", True)


# ---------- following sent jobs ----------
def follow(server_name: str, reply: dict):
    job_id = reply.get("id")
    if not job_id or reply.get("status") not in ("sent", "queued"):
        return              # an old server, or nothing printing yet
    with _locked("tracking.lock"):
        path = data_dir() / "tracking.json"
        items = [i for i in _read(path, []) if i["id"] != job_id]
        items.append({"id": job_id, "server": server_name, "file": reply.get("file", "Your file"),
                      "since": time.time(), "told": ""})
        _write(path, items[-30:])


def check(cfg: cl.ClientConfig) -> list:
    """Asks the server about followed jobs. -> [(title, message, ok)]."""
    path = data_dir() / "tracking.json"
    with _locked("tracking.lock"):
        items = _read(path, [])
    events, gone, told = [], set(), {}
    for item in items:
        if time.time() - item["since"] > FOLLOW_MINUTES * 60:
            gone.add(item["id"])
            continue
        try:
            state = cl.job_state(cfg.find(item["server"]), item["id"])
        except cl.Unreachable:
            continue
        except cl.ClientError:
            gone.add(item["id"])
            continue
        if state["state"] == "done":
            gone.add(item["id"])
            events.append(("Your print is ready ☕", f"{item['file']} has left the print queue on "
                                                     f"{item['server']}.", True))
        elif state["state"] == "problem" and state["message"] != item["told"]:
            told[item["id"]] = state["message"]
            events.append(("Check the printer", f"{state['printer']} {state['message']}. {item['file']} is "
                                                "waiting.", False))
        elif state["state"] not in ("printing", "problem"):
            gone.add(item["id"])
    if gone or told:
        with _locked("tracking.lock"):
            kept = [{**i, "told": told.get(i["id"], i["told"])} for i in _read(path, []) if i["id"] not in gone]
            _write(path, kept)
    return events


def tick() -> list:
    """One round of the background work. -> [(title, message, ok)] to show."""
    cfg = cl.ClientConfig()
    events = flush(cfg) + check(cfg)
    log = ActivityLog()
    for title, message, ok in events:
        log.add(f"{title}: {message}", ok=ok)
    if not cfg.data.get("notify_ready", True):
        events = [e for e in events if not e[0].startswith("Your print is ready")]
    return events


# ---------- jobs waiting on a server ----------
def release(cfg: cl.ClientConfig, server: cl.Server, code: str) -> dict:
    reply = cl.release(server, code)
    for r in reply.get("jobs", []):
        follow(server.name, r)
        if r.get("sheets_saved"):      # a held job's paper saving is only known now
            cl.ClientConfig().add_saved(r["sheets_saved"])
    return reply


def flip_continue(server: cl.Server, job_id: str) -> dict:
    reply = cl.flip_continue(server, job_id)
    follow(server.name, reply)
    return reply
