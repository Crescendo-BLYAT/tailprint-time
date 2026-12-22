#!/usr/bin/env python3
"""TailPrint server for Raspberry Pi / Linux (CUPS). Same API as the Windows app."""
import json, re, secrets, shutil, subprocess, sys, tempfile, time, platform
from pathlib import Path
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
import uvicorn

BASE = Path(__file__).resolve().parent
CFG_PATH = BASE / "config.json"
DIRECT_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"}
OFFICE_EXT = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf", ".txt"}
PAPERS = {"a3": "A3", "a4": "A4", "a5": "A5", "a6": "A6", "letter": "Letter", "legal": "Legal"}


def load_config():
    if CFG_PATH.exists():
        return json.loads(CFG_PATH.read_text())
    cfg = {"token": secrets.token_urlsafe(16), "port": 8631, "bind": None, "default_printer": None}
    CFG_PATH.write_text(json.dumps(cfg, indent=2))
    return cfg


CFG = load_config()


def run(cmd, timeout=120):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip() or f"{cmd[0]} failed")
    return r.stdout


def list_printers():
    return [l.strip() for l in run(["lpstat", "-e"]).splitlines() if l.strip()]


def to_pdf(src: Path) -> Path:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        raise RuntimeError("Office files need LibreOffice: sudo apt install libreoffice-writer libreoffice-calc libreoffice-impress")
    run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(src.parent), str(src)], timeout=180)
    pdf = src.with_suffix(".pdf")
    if not pdf.exists():
        raise RuntimeError("Conversion failed")
    return pdf


def auth(token):
    if not token or not secrets.compare_digest(token, CFG["token"]):
        raise HTTPException(401, "Wrong token")


app = FastAPI(title="TailPrint (Pi)")


@app.get("/printers")
def printers(x_token: str = Header(None)):
    auth(x_token)
    try:
        return {"printers": list_printers(), "host": platform.node()}
    except Exception as e:
        raise HTTPException(500, f"Couldn't list printers: {e}")


@app.post("/print")
def print_job(file: UploadFile = File(...), printer: str = Form(""), copies: int = Form(1),
              duplex: str = Form(""), mono: bool = Form(False), paper: str = Form(""),
              pages: str = Form(""), x_token: str = Header(None)):
    auth(x_token)
    name = Path(file.filename or "job").name
    ext = Path(name).suffix.lower()
    if ext not in DIRECT_EXT | OFFICE_EXT:
        raise HTTPException(415, f"Can't print '{ext or name}' files")
    pages = re.sub(r"\s+", "", pages)
    if pages and not re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", pages):
        raise HTTPException(400, "Bad page range (use e.g. 1-3,5)")
    cmd = ["lp", "-n", str(max(1, min(copies, 99))), "-o", "fit-to-page"]
    printer = printer or CFG.get("default_printer") or ""
    if printer:
        cmd += ["-d", printer]
    if duplex in ("long", "short"):
        cmd += ["-o", f"sides=two-sided-{duplex}-edge"]
    if mono:
        cmd += ["-o", "print-color-mode=monochrome"]
    if paper.lower() in PAPERS:
        cmd += ["-o", f"media={PAPERS[paper.lower()]}"]
    if pages:
        cmd += ["-o", f"page-ranges={pages}"]
    try:
        with tempfile.TemporaryDirectory(prefix="tailprint_") as tmp:
            src = Path(tmp) / f"job{ext}"
            with src.open("wb") as f:
                shutil.copyfileobj(file.file, f)
            if ext in OFFICE_EXT:
                src = to_pdf(src)
            run(cmd + [str(src)])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))
    return {"status": "sent", "file": name}


def tailscale_ip(wait=90):
    exe = shutil.which("tailscale")
    deadline = time.time() + wait
    while exe and time.time() < deadline:
        try:
            return run([exe, "ip", "-4"], timeout=10).split()[0]
        except Exception:
            time.sleep(3)
    return None


if __name__ == "__main__":
    if "--init" in sys.argv:
        print(f"Token: {CFG['token']}\nPort:  {CFG['port']}")
        sys.exit(0)
    bind = CFG.get("bind") or tailscale_ip()
    if not bind:
        sys.exit('Couldn\'t find the Tailscale IP. Is Tailscale running? (or set "bind" in config.json)')
    print(f"TailPrint (Pi) listening on http://{bind}:{CFG['port']}")
    uvicorn.run(app, host=bind, port=CFG["port"])
