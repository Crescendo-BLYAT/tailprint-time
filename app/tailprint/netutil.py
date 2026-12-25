import ipaddress
import json
import os
import shutil
import socket
from dataclasses import dataclass, field
from pathlib import Path

from .util import run

TS_V4 = ipaddress.ip_network("100.64.0.0/10")
TS_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")


def allowed(host: str, allow_lan: bool) -> bool:
    """Only Tailscale (and this PC itself, optionally the home LAN) may talk to the server."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip in TS_V4 or ip in TS_V6:
        return True
    return bool(allow_lan and ip.is_private)


@dataclass
class TailscaleInfo:
    installed: bool = False
    running: bool = False
    ip: str = ""
    dns: str = ""
    peers: dict = field(default_factory=dict)   # Tailscale address -> computer name


def tailscale_exe():
    p = shutil.which("tailscale")
    if p:
        return p
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            c = Path(base) / "Tailscale" / "tailscale.exe"
            if c.exists():
                return str(c)
    mac = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
    return str(mac) if mac.exists() else None


def _ip_from_interfaces() -> str:
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and ipaddress.ip_address(a.address) in TS_V4:
                    return a.address
    except Exception:
        pass
    return ""


def tailscale_info() -> TailscaleInfo:
    info = TailscaleInfo()
    exe = tailscale_exe()
    info.installed = bool(exe)
    if exe:
        try:
            data = json.loads(run([exe, "status", "--json"], timeout=6))
            info.running = data.get("BackendState") == "Running"
            me = data.get("Self") or {}
            info.ip = next((i for i in me.get("TailscaleIPs") or [] if "." in i), "")
            info.dns = (me.get("DNSName") or "").rstrip(".")
            for peer in (data.get("Peer") or {}).values():
                name = (peer.get("DNSName") or "").split(".")[0] or peer.get("HostName") or ""
                for ip in peer.get("TailscaleIPs") or []:
                    info.peers[ip] = name
        except Exception:
            pass
    if not info.ip:
        info.ip = _ip_from_interfaces()
        if info.ip:
            info.installed = info.running = True
    return info
