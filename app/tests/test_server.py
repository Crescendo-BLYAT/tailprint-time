import json
import threading

import pytest
from fastapi.testclient import TestClient

from tailprint import client as cl
from tailprint import api, devices, netutil, printers, printing, updates
from tailprint.api import create_app
from tailprint.config import Config
from tailprint.jobs import JobLog


@pytest.fixture
def server(monkeypatch):
    """The real API with a pretend printer: returns (config, client factory, printed jobs)."""
    cfg, printed = Config(), []
    monkeypatch.setattr(printers, "list_printers", lambda force=False: [printers.PrinterInfo("L310")])
    monkeypatch.setattr(printers, "problem", lambda name: "")
    monkeypatch.setattr(printing, "print_file", lambda src, opts: printed.append((src.suffix, opts)))
    app = create_app(cfg, JobLog())

    mine = devices.pairing_token()

    def client(ip="100.64.0.1", token=None, agent="okhttp/4.12.0"):
        return TestClient(app, client=(ip, 1234), headers={"X-Token": token or mine, "User-Agent": agent})
    return cfg, client, printed


def send(client, name="a.pdf", **data):
    return client.post("/print", files={"file": (name, b"x")}, data=data)


@pytest.mark.parametrize("ip,lan,ok", [
    ("100.64.0.1", False, True), ("127.0.0.1", False, True), ("fd7a:115c:a1e0::1", False, True),
    ("192.168.1.5", False, False), ("192.168.1.5", True, True), ("8.8.8.8", True, False), ("junk", True, False)])
def test_who_may_connect(ip, lan, ok):
    assert netutil.allowed(ip, lan) is ok


def test_outsiders_and_wrong_tokens_are_refused(server):
    _, client, printed = server
    assert send(client(ip="8.8.8.8")).status_code == 403
    assert send(client(token="wrong")).status_code == 401
    assert not printed


def test_print_passes_the_options_on(server):
    _, client, printed = server
    reply = send(client(), copies="2", duplex="long", mono="true")
    assert reply.json()["status"] == "sent" and "warning" not in reply.json()
    ext, opts = printed[0]
    assert (ext, opts.printer, opts.copies, opts.duplex, opts.mono) == (".pdf", "L310", 2, "long", True)


def test_apps_hear_of_a_new_release(server, monkeypatch):
    _, client, _ = server
    monkeypatch.setattr(updates, "latest", lambda: "")
    assert "latest" not in client().get("/printers").json()
    monkeypatch.setattr(updates, "latest", lambda: "9.9.9")
    assert client().get("/printers").json()["latest"] == "9.9.9"


def test_unsupported_file_and_unknown_printer(server):
    _, client, printed = server
    assert send(client(), name="a.exe").status_code == 415
    assert send(client(), printer="Nope").status_code == 400
    assert not printed


def test_printer_problem_is_a_warning_not_an_error(server, monkeypatch):
    _, client, printed = server
    monkeypatch.setattr(printers, "problem", lambda name: "is out of paper")
    reply = send(client())
    assert reply.status_code == 200 and reply.json()["status"] == "queued"
    assert "is out of paper" in reply.json()["warning"]
    assert len(printed) == 1


def test_paper_saver_options(server):
    _, client, printed = server
    assert "sheets_saved" not in send(client()).json()
    assert send(client(), nup="4", skip_blank="true").json()["sheets_saved"] == 0
    assert (printed[-1][1].nup, printed[-1][1].skip_blank) == (4, True)
    assert send(client(), nup="3").status_code == 400


def test_the_watch_reports_each_change_once(monkeypatch):
    turns = iter(["off", "off", "old", "old", "off", "on", "off"])
    stop, told, turn = threading.Event(), [], [""]

    def events(server):
        turn[0] = next(turns, None)
        if turn[0] is None:
            stop.set()
            turn[0] = "off"
        if turn[0] == "off":
            raise cl.Unreachable("off")
        if turn[0] == "old":
            raise cl.ClientError("Not Found")
        yield
        yield

    monkeypatch.setattr(cl, "events", events)
    cl.watch(None, lambda: told.append(turn[0]), stop, retry=0, old=0)
    assert told == ["off", "old", "off", "on", "on"]     # the second "on" is the stream ending


def test_a_connected_app_hears_that_the_server_is_there(server, monkeypatch):
    cfg, client, _ = server
    monkeypatch.setattr(api, "BEAT", 0.2)
    monkeypatch.setattr(updates, "latest", lambda: "9.9.9")
    app = create_app(cfg, JobLog())
    threading.Timer(1, app.state.closing.set).start()      # the test client waits for the stream to end
    with TestClient(app, client=("100.64.0.1", 1), headers={"X-Token": devices.pairing_token()}) as c:
        lines = c.get("/events").text.splitlines()
    assert len(lines) >= 2 and all(json.loads(line) == {"latest": "9.9.9"} for line in lines)
    assert client(token="wrong").get("/events").status_code == 401
