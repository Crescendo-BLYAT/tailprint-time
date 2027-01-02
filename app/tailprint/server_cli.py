"""tailprint-time-server: command-line TailPrint Time server (Linux, Raspberry Pi, also works on Windows)."""
import argparse
import platform
import signal
import sys
import time
import urllib.parse

from . import APP_NAME, LINKS, __version__, devices, guests, logs, netutil, printers, webprint
from .config import Config
from .jobs import JobLog
from .service import PrintService


def _pairing(cfg, token):
    ts = netutil.tailscale_info()
    lan = netutil.lan_ip()
    host = ts.dns or ts.ip or lan or platform.node()
    return netutil.pair_link(platform.node(), host, lan, cfg.get("port"), token), host, ts


def cmd_info(cfg, args):
    token = devices.pairing_token()
    link, host, ts = _pairing(cfg, token)
    print(f"{APP_NAME} server {__version__}")
    lan = netutil.lan_ip()
    port = cfg.get("port")
    gateway = bool(cfg.get("tailscale_gateway"))
    lan_on = bool(cfg.get("allow_lan"))
    if ts.online:
        addr = f"{ts.dns or ts.ip}:{port}"
    elif gateway and lan:
        addr = f"{lan}:{port} (via router)"
    else:
        addr = "(no Tailscale connection)"
    print(f"  Address : {addr}")
    print(f"  Local IP: {f'{lan}:{port}' if lan else '(no local network)'}")
    print(f"  Token   : {token}  (for one new device)")
    if gateway:
        print("  Network : Tailscale via router (subnet router)" + (" + home LAN" if lan_on else ""))
    else:
        print("  Network : Tailscale only" + (" + home LAN" if lan_on else "  (for Local IP: tailprint-time-server set lan on)"))
    if not gateway and not ts.installed:
        print("  ! Tailscale isn't installed on this computer (https://tailscale.com/download)")
        print("    If Tailscale runs on your router: tailprint-time-server set gateway on")
    elif not gateway and not ts.running:
        print("  ! Tailscale is installed but not connected (sudo tailscale up)")
    print(f"\nPairing link (paste into the client, or scan the QR in the Android app):\n  {link}\n")
    _print_qr(link)
    print("Print from any browser (iPhone, iPad, Chromebook...), no app needed. This link includes the token:")
    print(f"  {webprint.link(cfg, token, host=host)}")
    print("\nEach device keeps the token it paired with, so run `info` again for the next device.")
    return 0


def _print_qr(text):
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(text)
        qr.make(fit=True)
        qr.print_ascii(invert=True)
    except Exception:
        pass


def cmd_guest(cfg, args):
    if args.action == "list":
        live = guests.active()
        if not live:
            print("No guest passes. Make one with: tailprint-time-server guest new")
        for g in live:
            print(f"{g.id}  {g.name:<20} {g.time_left():>10} left, {g.jobs_left} print(s)  "
                  f"{'Wi-Fi + Tailscale' if g.lan else 'Tailscale'}")
        return 0
    if args.action == "revoke":
        if not args.name or not guests.revoke(args.name):
            print("Name or id of an existing pass needed (see `guest list`)", file=sys.stderr)
            return 1
        print(f"Revoked {args.name}")
        return 0
    g = guests.create(args.name or "Guest", args.hours, args.prints, args.printer or "", args.wifi)
    url = webprint.link(cfg, g.token, lan=g.lan)
    print(f"Guest pass for {g.name}: {g.jobs_left} print(s), ends in {g.time_left()}.")
    _print_qr(url)
    print(f"  {url}\n")
    if g.lan:
        print("The guest needs to be on your home Wi-Fi (or your Tailscale). With ufw, also allow the port from "
              f"your network: sudo ufw allow from 192.168.0.0/16 to any port {cfg.get('port')}")
    else:
        print("The guest's device needs Tailscale access to this computer. For home Wi-Fi guests add --wifi.")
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
    elif key == "gateway":
        cfg.set(tailscale_gateway=val.lower() in ("on", "yes", "true", "1"))
    elif key == "scale":
        if val not in ("fit", "shrink", "none"):
            print("scale must be fit, shrink or none", file=sys.stderr)
            return 1
        cfg.set(scale=val)
    elif key in ("reverse-backs", "normal-backs"):
        others = [n for n in cfg.get("flip_reverse") if n != val]
        cfg.set(flip_reverse=others + ([val] if key == "reverse-backs" else []))
    elif key == "awake":
        cfg.set(keep_awake=val.lower() in ("on", "yes", "true", "1"))
    elif key == "debug":
        cfg.set(debug_log=val.lower() in ("on", "yes", "true", "1"))
    print(f"{key} = {val}  (restart the server to apply)")
    return 0


def cmd_devices(cfg, args):
    if args.action == "list":
        rows = devices.devices()
        names = netutil.tailscale_info().peers
        if not rows:
            print("No devices have connected yet. Pair one with: tailprint-time-server info")
        for d in rows:
            name, details = devices.describe(d, names)
            note = "  ·  old shared token" if d.shared else ""
            print(f"{d.id}  {name:<20} {'  ·  '.join(details)}{note}")
        if devices.shared_on():
            print("\nThe old shared token from an earlier version still works. Pair your devices again, then turn it "
                  "off with: tailprint-time-server devices remove old")
        return 0
    if args.id == "old":
        devices.turn_off_shared()
        print("The old shared token no longer works.")
    elif args.id == "all":
        devices.remove_all()
        print("Every device was removed. Pair again with: tailprint-time-server info")
    elif args.id and devices.remove(args.id):
        print(f"Removed {args.id}")
    else:
        print("Give the id of a device from `devices list` (devices marked 'old shared token' go together: "
              "`devices remove old`), or 'all'", file=sys.stderr)
        return 1
    return 0


def cmd_new_token(cfg, args):
    devices.remove_all()
    print("Every device was removed. Pair again with: tailprint-time-server info")
    return 0


def cmd_about(cfg, args):
    print(f"{APP_NAME} server {__version__}, made by Crescendo_BLYAT\nFree to use. Like it? Buy me a coffee:")
    for k, v in LINKS.items():
        print(f"  {k:<7} {v}")
    return 0


def cmd_jobs(cfg, args):
    for j in JobLog().recent()[:30]:
        print(f"{'OK  ' if j.ok else 'FAIL'} {j.time}  {j.file} -> {j.printer} x{j.copies} {j.message}")
    return 0


def cmd_qr(cfg, args):
    from . import qrsheet, waiting
    try:
        names = _printer_names()
    except Exception as e:
        print(f"Couldn't list printers: {e}", file=sys.stderr)
        return 1
    if args.name not in names:
        print(f"No printer named '{args.name}'. Known: {', '.join(names) or '(none)'}", file=sys.stderr)
        return 1
    if args.save:
        qrsheet.make(args.name).save(args.save)
        print(f"Saved {args.save}")
    if args.print_it:
        qrsheet.print_sheet(args.name)
        print(f"QR sheet sent to {args.name}")
    if not (args.save or args.print_it):
        _print_qr(waiting.release_link(args.name))
        code = waiting.release_code(args.name)
        print(f"Code: {code[:4]}-{code[4:]}   (--print prints a sheet for the printer, --save FILE.png saves it)")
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
            _, host, _ = _pairing(cfg, "")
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
    sp = sub.add_parser("set", help="change a setting: port N | lan on/off | gateway on/off | scale fit/shrink/none | awake on/off | debug on/off | "
                                    "reverse-backs/normal-backs PRINTER (two-sided by hand)")
    sp.add_argument("key", choices=["port", "lan", "gateway", "scale", "awake", "debug", "reverse-backs",
                                   "normal-backs"])
    sp.add_argument("value")
    sp = sub.add_parser("qr", help="the QR code that releases held jobs at a printer")
    sp.add_argument("name", help="printer name (see `printers`)")
    sp.add_argument("--save", metavar="FILE.png")
    sp.add_argument("--print", dest="print_it", action="store_true")
    sp = sub.add_parser("devices", help="list paired devices, or remove one")
    sp.add_argument("action", nargs="?", choices=["list", "remove"], default="list")
    sp.add_argument("id", nargs="?", help="device id from the list, 'old' (the old shared token) or 'all'")
    sp = sub.add_parser("guest", help="let a visitor print for a while, without your token")
    sp.add_argument("action", choices=["new", "list", "revoke"])
    sp.add_argument("name", nargs="?", help="who it is for (new), or the pass to revoke")
    sp.add_argument("--hours", type=float, default=4, help="how long the pass works (default 4)")
    sp.add_argument("--prints", type=int, default=10, help="how many files may be printed (default 10)")
    sp.add_argument("--printer", help="printer to use (default: your default printer)")
    sp.add_argument("--wifi", action="store_true", help="let the guest connect over your home Wi-Fi")
    sub.add_parser("new-token", help="remove every paired device")
    sub.add_parser("jobs", help="show recent print jobs")
    sub.add_parser("about", help="version, support and links")
    args = ap.parse_args(argv)

    cfg = Config()
    handlers = {"run": cmd_run, "info": cmd_info, "printers": cmd_printers,
                "enable": cmd_enable, "disable": lambda c, a: cmd_enable(c, a, False),
                "default": cmd_default, "about": cmd_about, "guest": cmd_guest, "set": cmd_set, "devices": cmd_devices, "qr": cmd_qr, "new-token": cmd_new_token, "jobs": cmd_jobs}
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
