"""Printing over the local network when Tailscale or the internet is down."""
import requests
from fastapi.testclient import TestClient

from tailprint import client as cl
from tailprint import devices, netutil
from tailprint.api import create_app
from tailprint.config import Config
from tailprint.jobs import JobLog


def app_from(address, **settings):
    cfg = Config()
    cfg.set(**settings)
    return TestClient(create_app(cfg, JobLog()), client=(address, 50000))


def ask(app, token, nonce="abc"):
    return app.get("/prove", params={"id": devices.token_id(token), "nonce": nonce})


def test_pair_link_carries_the_local_address():
    s = cl.parse_pair_link(netutil.pair_link("Laptop", "laptop.tail.ts.net", "192.168.1.20", 8631, "t"))
    assert (s.url, s.local) == ("laptop.tail.ts.net:8631", "192.168.1.20:8631")
    assert cl.parse_pair_link("tailprint://pair?url=a:1&token=t").local == ""


def test_the_server_proves_it_holds_the_token():
    app = app_from("192.168.1.30", allow_lan=True)
    token = devices.pairing_token()
    assert ask(app, token).json()["proof"] == devices.proof(token, "abc")
    assert ask(app, "someone-else").status_code == 401
    assert devices.devices() == []       # asking claims nothing


def test_local_devices_stay_refused_unless_home_wifi_is_on():
    app = app_from("192.168.1.30", allow_lan=False)
    assert ask(app, devices.pairing_token()).status_code == 403


class Net:
    """Stands in for the network: whether the usual address answers, and what is at the local one."""

    def __init__(self, monkeypatch, usual_up, holds="secret"):
        self.sent = []
        monkeypatch.setattr(cl, "_answers", lambda base: usual_up)

        def get(url, params=None, **kw):
            return reply(200, {"proof": devices.proof(holds, params["nonce"])})

        def request(method, url, headers=None, **kw):
            self.sent.append((url, headers["X-Token"]))
            return reply(200, {"printers": ["P"], "default": "P", "local": "192.168.1.99:8631"})

        def reply(status, body):
            r = requests.Response()
            r.status_code = status
            r.json = lambda: body
            return r

        monkeypatch.setattr(cl.requests, "get", get)
        monkeypatch.setattr(cl.requests, "request", request)


SERVER = dict(name="Laptop", url="laptop:8631", token="secret", local="192.168.1.20:8631")


def test_falls_back_to_the_local_address(monkeypatch):
    net = Net(monkeypatch, usual_up=False)
    cl._request("GET", cl.Server(**SERVER), "/printers")
    assert net.sent == [("http://192.168.1.20:8631/printers", "secret")]


def test_uses_the_usual_address_while_it_answers(monkeypatch):
    net = Net(monkeypatch, usual_up=True)
    cl._request("GET", cl.Server(**SERVER), "/printers")
    assert net.sent == [("http://laptop:8631/printers", "secret")]


def test_the_token_is_not_sent_to_a_stranger(monkeypatch):
    net = Net(monkeypatch, usual_up=False, holds="not-ours")
    try:
        cl._request("GET", cl.Server(**SERVER), "/printers")
        raise AssertionError("should not have sent")
    except cl.Unreachable:
        pass
    assert net.sent == []


def test_a_new_local_address_is_remembered(monkeypatch):
    Net(monkeypatch, usual_up=True)
    cfg = cl.ClientConfig()
    cfg.add(cl.Server(**SERVER))
    cl.list_printers(cfg.find("Laptop"))
    assert cl.ClientConfig().find("Laptop").local == "192.168.1.99:8631"


def test_gateway_mode_allows_private_lan_ips():
    app = app_from("192.168.1.30", allow_lan=False, tailscale_gateway=True)
    token = devices.pairing_token()
    assert ask(app, token).json()["proof"] == devices.proof(token, "abc")
    assert app.get("/printers", headers={"X-Token": token}).status_code == 200


def test_gateway_mode_allows_tailscale_only_guest_pass_from_router_ip():
    from tailprint import guests
    g = guests.create("Visitor", hours=1, jobs=2, lan=False)
    app_off = app_from("192.168.1.1", allow_lan=False, tailscale_gateway=False)
    assert app_off.get("/printers", headers={"X-Token": g.token}).status_code == 403
    app_on = app_from("192.168.1.1", allow_lan=False, tailscale_gateway=True)
    assert app_on.get("/printers", headers={"X-Token": g.token}).status_code == 200
    app_lan_only = app_from("192.168.1.1", allow_lan=True, tailscale_gateway=False)
    assert app_lan_only.get("/printers", headers={"X-Token": g.token}).status_code == 403


def test_webprint_link_falls_back_to_lan_ip_without_tailscale(monkeypatch):
    from tailprint import webprint
    monkeypatch.setattr(netutil, "tailscale_info", lambda: netutil.TailscaleInfo())
    monkeypatch.setattr(netutil, "lan_ip", lambda: "192.168.1.44")
    cfg = Config()
    cfg.set(port=8631)
    assert webprint.link(cfg, "tok").startswith("http://192.168.1.44:8631/#k=tok")


def test_lan_url_without_local_still_verifies_proof(monkeypatch):
    net = Net(monkeypatch, usual_up=True, holds="not-ours")
    srv = cl.Server(name="Gateway", url="192.168.1.20:8631", token="secret", local="")
    try:
        cl._request("GET", srv, "/printers")
        raise AssertionError("should not have sent")
    except cl.Unreachable:
        pass
    assert net.sent == []


def test_lan_url_matching_local_still_verifies_proof(monkeypatch):
    net = Net(monkeypatch, usual_up=True, holds="not-ours")
    srv = cl.Server(name="Gateway", url="192.168.1.20:8631", token="secret", local="192.168.1.20:8631")
    try:
        cl._request("GET", srv, "/printers")
        raise AssertionError("should not have sent")
    except cl.Unreachable:
        pass
    assert net.sent == []


def test_cli_set_gateway_and_info(monkeypatch, capsys):
    from tailprint import server_cli
    monkeypatch.setattr(netutil, "tailscale_info", lambda: netutil.TailscaleInfo())
    monkeypatch.setattr(netutil, "lan_ip", lambda: "192.168.1.20")
    assert server_cli.main(["set", "gateway", "on"]) == 0
    assert Config().get("tailscale_gateway") is True
    capsys.readouterr()
    assert server_cli.main(["info"]) == 0
    out = capsys.readouterr().out
    assert "192.168.1.20:8631 (via router)" in out
    assert "Tailscale via router (subnet router)" in out
    assert "Tailscale isn't installed" not in out

