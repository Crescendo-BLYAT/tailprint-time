import pytest
from fastapi.testclient import TestClient

from tailprint import api, guests, printers, printing
from tailprint.config import Config
from tailprint.jobs import JobLog

TAILNET, WIFI, OUTSIDE = "100.101.102.103", "192.168.1.50", "8.8.8.8"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    found = [printers.PrinterInfo("Epson", is_default=True), printers.PrinterInfo("Office")]
    monkeypatch.setattr(printers, "list_printers", lambda force=False: found)
    monkeypatch.setattr(printers, "problem", lambda name: "")
    printed = []
    monkeypatch.setattr(printing, "print_file", lambda src, opts: printed.append(opts))
    cfg, jobs = Config(), JobLog()
    app = api.create_app(cfg, jobs)

    def client(ip=TAILNET, token=None):
        return TestClient(app, client=(ip, 5000), headers={"X-Token": token or ""})
    return cfg, jobs, printed, client


def send(c, name="a.pdf", data=b"%PDF-1.4", **form):
    return c.post("/print", files={"file": (name, data)}, data=form)


def test_owner_prints_from_tailscale_only(server):
    cfg, _, printed, client = server
    assert send(client(token=cfg.get("token"))).status_code == 200
    assert send(client(WIFI, cfg.get("token"))).status_code == 403
    assert len(printed) == 1


def test_page_is_served_on_tailscale_and_has_no_secret(server):
    cfg, _, _, client = server
    r = client().get("/")
    assert r.status_code == 200 and "TailPrint Time" in r.text and cfg.get("token") not in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert client().get("/web/logo.png").status_code == 200
    assert client().get("/web/config.json").status_code == 404
    assert client(WIFI).get("/").status_code == 403


def test_wifi_pass_opens_wifi_to_its_holder_only(server):
    cfg, _, _, client = server
    g = guests.create("Ana", lan=True)
    assert client(WIFI).get("/").status_code == 200
    assert send(client(WIFI, g.token)).status_code == 200
    assert client(WIFI).get("/printers").status_code == 403
    assert send(client(WIFI, cfg.get("token"))).status_code == 403
    assert send(client(OUTSIDE, g.token)).status_code == 403
    guests.revoke(g.id)
    assert client(WIFI).get("/").status_code == 403
    assert send(client(WIFI, g.token)).status_code == 403


def test_tailscale_only_pass_is_refused_on_wifi(server):
    _, _, _, client = server
    g = guests.create("Ben")
    assert send(client(WIFI, g.token)).status_code == 403
    assert send(client(TAILNET, g.token)).status_code == 200


def test_guest_limits(server):
    _, jobs, printed, client = server
    c = client(token=guests.create("Ana", jobs=2, printer="Office").token)
    assert c.get("/printers").json() == {"printers": ["Office"], "default": "Office"}
    assert send(c, "a.docx").status_code == 415
    assert send(c, printer="Epson").status_code == 400
    assert send(c, data=b"x" * (guests.MAX_BYTES + 1)).status_code == 413
    assert send(c, copies=50).status_code == 200
    assert printed[-1].copies == guests.MAX_COPIES and printed[-1].printer == "Office"
    assert jobs.recent()[0].file == "a.pdf (guest: Ana)"
    assert send(c).status_code == 200
    assert send(c).status_code == 401
    assert len(printed) == 2


def test_failed_print_does_not_use_up_the_pass(server, monkeypatch):
    _, _, _, client = server
    c = client(token=guests.create(jobs=1).token)

    def broken(src, opts):
        raise printing.PrintError("out of coffee")
    monkeypatch.setattr(printing, "print_file", broken)
    assert send(c).status_code == 500
    assert c.get("/session").json()["jobs_left"] == 1


def test_pass_expires(server, monkeypatch):
    _, _, _, client = server
    g = guests.create(hours=1)
    later = guests.time.time() + 3601
    monkeypatch.setattr(guests.time, "time", lambda: later)
    assert client(token=g.token).get("/session").status_code == 401
    assert guests.active() == [] and not guests.lan_open()


def test_damaged_guest_file_lets_nobody_in(server):
    _, _, _, client = server
    guests._path().write_text("{ not json")
    assert client(token="anything").get("/session").status_code == 401
    assert client(WIFI).get("/").status_code == 403


def test_non_ascii_token_is_refused_not_an_error(server):
    _, _, _, client = server
    assert client().get("/session", headers={"X-Token": b"caf\xc3\xa9"}).status_code == 401
