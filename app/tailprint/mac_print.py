"""macOS: "Send to TailPrint Time" in the PDF menu of every app's Print dialog (a "PDF Service").

macOS keeps the system CUPS folders read-only, so this stands in for the Windows virtual printer
and the Linux CUPS plug-in. macOS runs the script below with: title, CUPS options, PDF path."""
import logging
import shlex
import sys
from pathlib import Path

from . import client as cl
from . import logs, papers, sending
from .client_activity import ActivityLog
from .util import notify

NAME = "Send to TailPrint Time"
APP_EXE = "/Applications/TailPrint Time Client.app/Contents/MacOS/TailPrint Time Client"


def service_path() -> Path:
    return Path.home() / "Library" / "PDF Services" / NAME


def _command() -> list:
    if getattr(sys, "frozen", False):
        # the command-line tool is frozen too, but only the app can show the "ask me" window
        return [sys.executable if ".app/" in sys.executable else APP_EXE]
    return [sys.executable, "-m", "tailprint.client_gui_main"]


def script() -> str:
    cmd = " ".join(shlex.quote(c) for c in _command())
    return f"""#!/bin/sh
# Added by TailPrint Time. $1 = title, $2 = print options, last argument = the PDF
title=$(printf %s "$1" | tr '/:' '__' | cut -c1-80)
for pdf; do :; done
base="$HOME/Library/Application Support/TailPrint Time/jobs"
mkdir -p "$base" && dir=$(mktemp -d "$base/job.XXXXXX") || exit 1
job="$dir/${{title:-document}}.pdf"
cp "$pdf" "$job" || exit 1
nohup {cmd} --pdf-service "$job" >/dev/null 2>&1 &
"""


def installed() -> bool:
    return service_path().exists()


def install():
    path = service_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script(), encoding="utf-8")
    path.chmod(0o755)


def remove():
    service_path().unlink(missing_ok=True)


def handle(job: str):
    """Send the job with the saved settings, or open the small dialog ("Ask me before sending")."""
    path = Path(job)
    cfg = cl.ClientConfig()
    logs.apply(cfg.data.get("debug_log"), "mac_print.log")
    if cfg.data.get("agent_auto", True):
        try:
            pr = cfg.prefs()
            server = cfg.find(pr["server"] or None)
            try:
                names, default = cl.list_printers(server)
                printer = pr["printer"] if pr["printer"] in names else default
            except cl.Unreachable:
                printer = pr["printer"]
            r = sending.send(server, path, printer=printer, copies=pr["copies"], duplex=pr["duplex"],
                             mono=pr["mono"], paper=pr["paper"] or papers.from_pdf(path),
                             orientation=pr["orientation"], hold=pr["hold"],
                             nup=pr["nup"], skip_blank=pr["skip_blank"])
            msg = f"Sent {path.name} to {printer or 'the default printer'} on {server.name}"
            if r.get("warning"):
                ActivityLog().add("⚠ " + r["warning"], ok=False)
                notify("Check the printer", r["warning"])
            elif r["status"] == "held":
                notify("Held on the server", "Scan the QR code on the printer to print it.")
            elif r["status"] == "flip":
                ActivityLog().add("✔ First side sent. " + r["instructions"])
                notify("Turn the paper over", "Then press Continue on the client's Waiting page.")
            else:
                ActivityLog().add("✔ " + msg)
                notify("Printed ✔", msg)
            path.unlink(missing_ok=True)
            path.parent.rmdir()
            return
        except Exception as e:  # fall through to the dialog so the job isn't lost
            logging.getLogger("tailprint.mac").exception("auto send failed")
            ActivityLog().add(f"✘ Couldn't send: {e}", ok=False)
            notify("TailPrint Time: print failed", str(e))
    from .client_gui import JobDialog
    import customtkinter as ctk
    ctk.set_appearance_mode("system")
    JobDialog([str(path)], delete_after=True).mainloop()
