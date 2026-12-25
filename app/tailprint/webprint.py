"""Web print: a page served by the print server itself, so anything with a browser can print
(iPhone, iPad, Chromebook, a friend's phone) without installing an app."""
import platform
import socket
import urllib.parse

from fastapi.responses import FileResponse

from . import netutil
from .paths import asset

FILES = {"logo.png": "logo.png", "kofi.png": "logo_kofi.png", "paypal.png": "logo_paypal.png",
         "reddit.png": "logo_reddit.png"}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-cache",
}


def is_page(method: str, path: str) -> bool:
    return method == "GET" and (path == "/" or path.startswith("/web/"))


def register(app):
    @app.get("/")
    def page():
        return FileResponse(asset("web.html"), media_type="text/html", headers=HEADERS)

    @app.get("/web/{name}")
    def picture(name: str):
        from fastapi import HTTPException
        if name not in FILES:
            raise HTTPException(404)
        return FileResponse(asset(FILES[name]), media_type="image/png")


def lan_ip() -> str:
    """This computer's address on the home network ("" if it can't be told)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # picks the outgoing interface; nothing is sent
            ip = s.getsockname()[0]
        if not netutil.allowed(ip, False) and netutil.allowed(ip, True):
            return ip
    except OSError:
        pass
    return ""


def link(cfg, token: str, lan: bool = False, host: str = "") -> str:
    """The address to open in a browser. The secret is after '#', so it is never sent in a URL."""
    if lan:
        host = lan_ip() or host
    if not host:
        ts = netutil.tailscale_info()
        host = ts.dns or ts.ip or platform.node()
    return f"http://{host}:{cfg.get('port')}/#k={urllib.parse.quote(token)}"
