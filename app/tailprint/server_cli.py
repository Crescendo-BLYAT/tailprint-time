"""tailprint-time-server: command-line TailPrint Time server (Linux, Raspberry Pi, also works on Windows)."""
import argparse
import platform
import signal
import sys
import time
import urllib.parse

from . import APP_NAME, LINKS, __version__, logs, netutil, printers
from .config import Config
from .jobs import JobLog
from .service import PrintService


def _pairing(cfg):
    ts = netutil.tailscale_info()
    host = ts.dns or ts.ip or platform.node()
    q = urllib.parse.urlencode({"name": platform.node(), "url": f"{host}:{cfg.get('port')}",
                                "token": cfg.get("token")})
    return f"tailprint://pair?{q}", host, ts


def cmd_info(cfg, args):
    link, host, ts = _pairing(cfg)
    print(f"{APP_NAME} server {__version__}")
    print(f"  Address : {host}:{cfg.get('port')}")
    print(f"  Token   : {cfg.get('token')}")
    print(f"  Network : Tailscale only" + (" + home LAN" if cfg.get("allow_lan") else ""))
    if not ts.installed:
        print("  ! Tailscale isn't installed on this computer (https://tailscale.com/download)")
    elif not ts.running:
        print("  ! Tailscale is installed but not connected (sudo tailscale up)")
    print(f"\nPairing link (paste into the client, or scan the QR in the Android app):\n  {link}\n")
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(link)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass
    return 0


def cmd_printers(cfg, args):
    try:
        items = printers.list_printers(force=True)
    except Exception as e:
        print(f"Couldn't list printers: {e}", file=sys.stderr)
        return 1
    if not items:
        print("No printers found. Add one in CUPS (http://localhost:631/admin) or Windows Settings.")
        return 0
    default = printers.default_printer_name(cfg)
    for p in items:
        on = cfg.printer_enabled(p.name, p.virtual)
        flags = ("default " if p.name == default else "") + ("virtual" if p.virtual else "")
        print(f"[{'x' if on else ' '}] {p.name:<28} {p.status:<9} {p.driver or '-'}  {flags.strip()}")
    print("\n[x] = available to phones/clients.  Change with: enable / disable / default NAME")
    return 0


def _printer_names():
    return [p.name for p in printers.list_printers(force=True)]


def cmd_enable(cfg, args, value=True):
    try:
        names = _printer_names()
    except Exception as e:
        print(f"Couldn't list printers: {e}", file=sys.stderr)
        return 1
    if args.name not in names:
        print(f"No printer named '{args.name}'. Known: {', '.join(names) or '(none)'}", file=sys.stderr)
        return 1
    m = dict(cfg.get("printer_enabled"))
    m[args.name] = value
    cfg.set(printer_enabled=m)
    print(f"{args.name}: {'enabled' if value else 'disabled'}")
    return 0


def cmd_default(cfg, args):
    rc = cmd_enable(cfg, args, True)
    if rc == 0:
        cfg.set(default_printer=args.name)
        print(f"Default printer: {args.name}")
    return rc


def cmd_set(cfg, args):
    key, val = args.key, args.value
    if key == "port":
        port = int(val)
        if not 1024 <= port <= 65535:
            print("Port must be 1024-65535", file=sys.stderr)
            return 1
        cfg.set(port=port)
    elif key == "lan":
        cfg.set(allow_lan=val.lower() in ("on", "yes", "true", "1"))
    elif key == "scale":
        if val not in ("fit", "shrink", "none"):
            print("scale must be fit, shrink or none", file=sys.stderr)
            return 1
        cfg.set(scale=val)
    elif key == "awake":
        cfg.set(keep_awake=val.lower() in ("on", "yes", "true", "1"))
    elif key == "debug":
        cfg.set(debug_log=val.lower() in ("on", "yes", "true", "1"))
    print(f"{key} = {val}  (restart the server to apply)")
    return 0


def cmd_new_token(cfg, args):
    print("New token:", cfg.regenerate_token())
    print("Re-pair your phones/clients with the new token (restart the server to apply).")
    return 0


def cmd_about(cfg, args):
    print(f"{APP_NAME} server {__version__}, made by Crescendo\nFree to use. Like it? Buy me a coffee:")
    for k, v in LINKS.items():
        print(f"  {k:<7} {v}")
    return 0


def cmd_jobs(cfg, args):
    for j in JobLog().recent()[:30]:
        print(f"{'OK  ' if j.ok else 'FAIL'} {j.time}  {j.file} -> {j.printer} x{j.copies} {j.message}")
    return 0


def cmd_run(cfg, args):
    logs.apply(cfg.get("debug_log"), "tailprint.log")
    jobs = JobLog()
    svc = PrintService(cfg, jobs)
    svc.on_job = lambda j: print(f"{'OK  ' if j.ok else 'FAIL'} {j.time}  {j.file} -> {j.printer} "
                                 f"x{j.copies} {j.message}", flush=True)
    stop = {"now": False}
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.update(now=True))
    svc.start()
    announced = False
    while not stop["now"]:
        st = svc.state
        if st == "running" and not announced:
            link, host, _ = _pairing(cfg)
            print(f"{APP_NAME} server listening on port {cfg.get('port')}  ({host})", flush=True)
            print("Run `tailprint-time-server info` for the token and pairing QR.", flush=True)
            announced = True
        elif st in ("error", "stopped"):
            print(svc.error or "Server stopped", file=sys.stderr)
            return 1
        time.sleep(0.4)
    svc.stop()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tailprint-time-server",
                                 description=f"{APP_NAME} server: print from phones and other computers over Tailscale.")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("run", help="run the server in the foreground (default)")
    sub.add_parser("info", help="show address, token, pairing link and QR code")
    sub.add_parser("printers", help="list printers and which are shared")
    for name, hlp in (("enable", "share a printer"), ("disable", "stop sharing a printer"),
                      ("default", "set the default printer")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("name", help="printer name (see `printers`)")
    sp = sub.add_parser("set", help="change a setting: port N | lan on/off | scale fit/shrink/none | awake on/off | debug on/off")
    sp.add_argument("key", choices=["port", "lan", "scale", "awake", "debug"])
    sp.add_argument("value")
    sub.add_parser("new-token", help="create a new token")
    sub.add_parser("jobs", help="show recent print jobs")
    sub.add_parser("about", help="version, support and links")
    args = ap.parse_args(argv)

    cfg = Config()
    handlers = {"run": cmd_run, "info": cmd_info, "printers": cmd_printers,
                "enable": cmd_enable, "disable": lambda c, a: cmd_enable(c, a, False),
                "default": cmd_default, "about": cmd_about, "set": cmd_set, "new-token": cmd_new_token, "jobs": cmd_jobs}
    return handlers[args.cmd or "run"](cfg, args)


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
