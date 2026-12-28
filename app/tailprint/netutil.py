import ipaddress
import json
import os
import shutil
import socket
import urllib.parse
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
    online: bool = False    # connected right now: signed in, running and reaching Tailscale
    ip: str = ""
    dns: str = ""
    peers: dict = field(default_factory=dict)   # Tailscale address -> computer name


def pair_link(name: str, host: str, lan: str, port, token: str) -> str:
    q = {"name": name, "url": f"{host}:{port}", "token": token}
    if lan:
        q["local"] = f"{lan}:{port}"
    return "tailprint://pair?" + urllib.parse.urlencode(q)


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
            info.online = info.running and me.get("Online") is not False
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
            info.installed = info.running = info.online = True
    return info


# adapters that only lead to virtual machines and containers, never to the other devices in the house
VIRTUAL_ADAPTERS = ("vethernet", "veth", "docker", "br-", "virbr", "vmware", "virtualbox", "vmnet", "wsl", "tailscale")


def is_lan_ip(host: str) -> bool:
    """A private IPv4 address of a home or office network (not Tailscale, not this computer only)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.version == 4 and ip.is_private and not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def lan_ip() -> str:
    """This computer's address on the local network ("" if it has none). Needs no internet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # picks the outgoing interface; nothing is sent
            ip = s.getsockname()[0]
        if is_lan_ip(ip):
            return ip
    except OSError:
        pass
    try:  # a network without a way out to the internet has no "outgoing" interface
        import psutil
        up = psutil.net_if_stats()
        for name, addrs in sorted(psutil.net_if_addrs().items()):
            if name.lower().startswith(VIRTUAL_ADAPTERS) or not (name in up and up[name].isup):
                continue
            for a in addrs:
                if a.family == socket.AF_INET and is_lan_ip(a.address):
                    return a.address
    except Exception:
        pass
    return ""
