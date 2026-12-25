"""tailprint-time: command-line client for a TailPrint Time server."""
import argparse
import sys

from . import APP_NAME, LINKS, __version__
from . import client as cl
from . import papers, sending


def _paper(value: str) -> str:
    value = value.strip().lower()
    if not papers.size_of(value):
        raise argparse.ArgumentTypeError(f"unknown paper size '{value}' (use WIDTHxHEIGHTmm or one of: "
                                         f"{', '.join(papers.SIZES_MM)})")
    return value


def cmd_pair(cfg, a):
    s = cl.parse_pair_link(a.link)
    if a.name:
        s.name = a.name
    cfg.add(s)
    names, default = cl.list_printers(s)
    print(f"Paired with '{s.name}' ({s.url}). Printers: {', '.join(names) or '(none enabled)'}")


def cmd_add(cfg, a):
    s = cl.Server(a.name, a.url, a.token)
    names, default = cl.list_printers(s)  # verifies address + token before saving
    cfg.add(s)
    print(f"Added '{s.name}'. Printers: {', '.join(names) or '(none enabled)'}")


def cmd_about(cfg, a):
    print(f"{APP_NAME} client {__version__}, made by Crescendo_BLYAT\nFree to use. Like it? Buy me a coffee:")
    for k, v in LINKS.items():
        print(f"  {k:<7} {v}")


def cmd_servers(cfg, a):
    servers = cfg.servers()
    if not servers:
        print("No servers. Pair one with: tailprint-time pair \"tailprint://pair?...\"")
    for s in servers:
        mark = "*" if s.name.lower() == cfg.data["default"].lower() else " "
        print(f"{mark} {s.name:<20} {s.url}")


def cmd_remove(cfg, a):
    cfg.remove(a.name)
    print(f"Removed {a.name}")


def cmd_default(cfg, a):
    cfg.set_default(cfg.find(a.name).name)
    print(f"Default server: {cfg.find(a.name).name}")


def cmd_printers(cfg, a):
    s = cfg.find(a.server)
    names, default = cl.list_printers(s)
    print(f"Printers on {s.name}:")
    for n in names:
        print(f"  {n}{'   (default)' if n == default else ''}")
    if not names:
        print("  (none enabled on the server)")


def cmd_print(cfg, a):
    s = cfg.find(a.server)
    failed = 0
    for f in a.files:
        try:
            duplex = f"hand-{a.duplex or 'long'}" if a.by_hand else a.duplex or ""
            r = sending.send(s, f, a.printer or "", a.copies, duplex, a.mono, a.paper or "",
                             a.pages or "", a.orientation or "", a.hold,
                             a.per_sheet, a.skip_blank)
            if r["status"] == "held":
                print(f"⏸ {f}: held on {s.name}. Scan the QR on the printer, or: tailprint-time release CODE")
            elif r["status"] == "flip":
                print(f"↻ {f}: {r['instructions']}\n  Then run: tailprint-time continue {r['id']}")
            elif r.get("warning"):
                print(f"⚠ {f}: {r['warning']}")
            else:
                saved = f"  ({cl.saved_text(r['sheets_saved'])})" if r.get("sheets_saved") else ""
                print(f"✔ {f} -> {r.get('printer', '')}{saved}")
        except cl.ClientError as e:
            failed += 1
            print(f"✘ {f}: {e}", file=sys.stderr)
    return 1 if failed else 0


def cmd_waiting(cfg, a):
    for title, message, _ok in sending.tick():     # also sends what was kept while a server was off
        print(f"{title}: {message}")
    for j in sending.outbox():
        print(f"{j['id']}  not sent yet     {j['file']} -> {j['server']}  {j['error']}")
    s = cfg.find(a.server)
    for j in cl.waiting_jobs(s):
        what = "held" if j["stage"] == "held" else "turn paper over"
        print(f"{j['id']}  {what:<15}  {j['file']} -> {j['printer']} on {s.name}")


def cmd_release(cfg, a):
    reply = sending.release(cfg, cfg.find(a.server), a.code)
    for r in reply["jobs"]:
        print(f"✔ {r['file']} -> {reply['printer']}")
        if r["status"] == "flip":
            print(f"  {r['instructions']}\n  Then run: tailprint-time continue {r['id']}")
    if not reply["jobs"]:
        print(f"Nothing of yours is held for {reply['printer']}")


def cmd_continue(cfg, a):
    r = sending.flip_continue(cfg.find(a.server), a.id)
    print(r.get("warning") or f"✔ Back side sent to {r['printer']}")


def cmd_cancel(cfg, a):
    if any(j["id"] == a.id for j in sending.outbox()):
        sending.drop(a.id)
    else:
        cl.cancel(cfg.find(a.server), a.id)
    print("Cancelled")


def cmd_cups(cfg, a):
    from . import cups_setup
    if sys.platform == "darwin":
        raise cl.ClientError("macOS doesn't allow CUPS plug-ins. Use: tailprint-time print-menu install")
    if a.action == "list":
        qs = cups_setup.queues_for()
        if not qs:
            print("No TailPrint queues. Add some with: tailprint-time cups add")
        for q, uri in qs:
            print(f"  {q:<40} {uri}")
        return
    s = cfg.find(a.server)
    if a.action == "add":
        made = cups_setup.add(s, a.printer or None)
        print(f"Added {len(made)} printer(s) from '{s.name}' to the system print dialogs:")
        for q in made:
            print(f"  {q}")
        print("They now appear in LibreOffice, Firefox, GNOME/KDE apps... (Print -> choose the printer).")
    else:
        removed = cups_setup.remove(s.name)
        print(f"Removed {len(removed)} printer(s) of '{s.name}'")


def cmd_print_menu(cfg, a):
    from . import mac_print
    if sys.platform != "darwin":
        raise cl.ClientError("print-menu is for macOS (Linux: tailprint-time cups add)")
    if a.action == "install":
        mac_print.install()
        print("Added. In any app: File > Print > PDF menu > Send to TailPrint Time")
    elif a.action == "remove":
        mac_print.remove()
        print("Removed")
    else:
        print("installed" if mac_print.installed() else "not installed")


def cmd_ping(cfg, a):
    s = cfg.find(a.server)
    names, _ = cl.list_printers(s)
    print(f"✔ {s.name} reachable, {len(names)} printer(s)")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tailprint-time",
                                 description=f"{APP_NAME} client: print files on a TailPrint Time server.")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("pair", help="add a server from its pairing link")
    sp.add_argument("link")
    sp.add_argument("--name", help="call the server something else")
    sp = sub.add_parser("add", help="add a server by hand")
    sp.add_argument("name"); sp.add_argument("url", help="host:port"); sp.add_argument("token")
    sub.add_parser("servers", help="list saved servers")
    sub.add_parser("about", help="version, support and links")
    sp = sub.add_parser("remove", help="forget a server"); sp.add_argument("name")
    sp = sub.add_parser("default", help="choose the default server"); sp.add_argument("name")
    sp = sub.add_parser("printers", help="list printers on a server"); sp.add_argument("-s", "--server")
    sp = sub.add_parser("ping", help="test the connection"); sp.add_argument("-s", "--server")
    sp = sub.add_parser("cups", help="Linux: add/remove the server's printers in the system print dialogs")
    sp.add_argument("action", choices=["add", "remove", "list"])
    sp.add_argument("-s", "--server")
    sp.add_argument("-p", "--printer", action="append", help="only this printer (repeatable)")

    sp = sub.add_parser("print-menu", help="macOS: add/remove 'Send to TailPrint Time' in the Print dialog")
    sp.add_argument("action", choices=["install", "remove", "status"])

    sp = sub.add_parser("print", help="print one or more files")
    sp.add_argument("files", nargs="+")
    sp.add_argument("-s", "--server", help="server name (default: your default server)")
    sp.add_argument("-p", "--printer", help="printer name (default: the server's default)")
    sp.add_argument("-n", "--copies", type=int, default=1)
    sp.add_argument("--duplex", choices=["long", "short"], help="two-sided printing")
    sp.add_argument("--mono", action="store_true", help="black & white")
    sp.add_argument("--paper", type=_paper, help="paper size: a4, letter, legal, f4, ... or WIDTHxHEIGHTmm")
    sp.add_argument("--pages", help="page range, e.g. 1-3,5")
    sp.add_argument("--orientation", choices=["portrait", "landscape"])
    sp.add_argument("--per-sheet", type=int, choices=[1, 2, 4], default=1, help="paper saver: pages on one sheet")
    sp.add_argument("--skip-blank", action="store_true", help="paper saver: leave out blank pages")
    sp.add_argument("--by-hand", action="store_true",
                    help="two-sided for a printer that can't: print one side, turn the stack, then `continue`")
    sp.add_argument("--hold", action="store_true", help="print only once you scan the QR code on the printer")

    sp = sub.add_parser("waiting", help="list jobs that wait (and send those kept while a server was off)")
    sp.add_argument("-s", "--server")
    sp = sub.add_parser("release", help="print your held jobs, using the code under the printer's QR")
    sp.add_argument("code"); sp.add_argument("-s", "--server")
    for name, hlp in (("continue", "print the back side of a two-sided-by-hand job"), ("cancel", "drop a waiting job")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("id", help="from `waiting`"); sp.add_argument("-s", "--server")

    a = ap.parse_args(argv)
    cfg = cl.ClientConfig()
    handlers = {"pair": cmd_pair, "add": cmd_add, "servers": cmd_servers, "remove": cmd_remove,
                "default": cmd_default, "about": cmd_about, "cups": cmd_cups, "printers": cmd_printers, "print": cmd_print, "ping": cmd_ping,
                "print-menu": cmd_print_menu, "waiting": cmd_waiting, "release": cmd_release,
                "continue": cmd_continue, "cancel": cmd_cancel}
    try:
        return handlers[a.cmd](cfg, a) or 0
    except cl.ClientError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


def _run():
    try:
        return main()
    except BrokenPipeError:  # e.g. `... | head`
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 0
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(_run())
