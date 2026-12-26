"""Held jobs, two-sided by hand, sending later, and "print it once"."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tailprint import client as cl
from tailprint import devices, printers, printing, sending, waiting
from tailprint.api import create_app
from tailprint.config import Config
from tailprint.jobs import JobLog


def pdf(path: Path, pages: int) -> Path:
    """Each page is a little wider than the one before, so they can be told apart afterwards."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument.new()
    for i in range(pages):
        doc.new_page(100 + i, 200)
    doc.save(str(path))
    doc.close()
    return path


def widths(path) -> list:
    """-> page numbers in the file, 1-based; 0 for a blank page added at the end of a job."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(path))
    out = [round(doc[i].get_size()[0]) - 99 for i in range(len(doc))]
    doc.close()
    return out


@pytest.fixture
def server(monkeypatch):
    cfg, printed = Config(), []
    monkeypatch.setattr(printers, "list_printers", lambda force=False: [printers.PrinterInfo("L310")])
    monkeypatch.setattr(printers, "problem", lambda name: "")

    def pretend(src, opts):
        printed.append((widths(src) if src.suffix == ".pdf" else src.suffix, opts))
    monkeypatch.setattr(printing, "print_file", pretend)
    app = create_app(cfg, JobLog())

    def client(token=None):
        return TestClient(app, client=("100.64.0.1", 1), headers={"X-Token": token or devices.pairing_token()})
    return cfg, client, printed


def send(c, path, **data):
    with open(path, "rb") as f:
        return c.post("/print", files={"file": (path.name, f)}, data=data)


def paired(client):
    c = client(devices.pairing_token())
    c.get("/printers")          # the first request claims the token
    return c


def test_a_held_job_waits_for_its_senders_scan(server, tmp_path):
    _, client, printed = server
    me, other = paired(client), paired(client)
    reply = send(me, pdf(tmp_path / "secret.pdf", 1), hold="true").json()
    assert reply["status"] == "held" and not printed

    code = waiting.release_code("L310")
    assert other.post("/waiting/release", data={"code": code}).json()["jobs"] == []
    assert not printed
    assert me.post("/waiting/release", data={"code": "AAAAAAAA"}).status_code == 404
    done = me.post("/waiting/release", data={"code": f"{code[:4]}-{code[4:].lower()}"}).json()
    assert [j["file"] for j in done["jobs"]] == ["secret.pdf"] and len(printed) == 1
    assert me.get("/waiting").json()["jobs"] == []


def test_the_qr_holds_no_token(server):
    link = waiting.release_link("L310")
    assert "token" not in link and devices.pairing_token() not in link


def test_held_jobs_can_be_cancelled_and_expire(server, tmp_path, monkeypatch):
    _, client, printed = server
    me, other = paired(client), paired(client)
    one = send(me, pdf(tmp_path / "a.pdf", 1), hold="true").json()["id"]
    assert other.delete(f"/waiting/{one}").status_code == 404
    assert me.delete(f"/waiting/{one}").status_code == 200
    two = send(me, pdf(tmp_path / "b.pdf", 1), hold="true").json()["id"]
    later = waiting.time.time() + waiting.KEEP_HOURS * 3600 + 5
    monkeypatch.setattr(waiting.time, "time", lambda: later)
    assert me.get("/waiting").json()["jobs"] == []
    assert me.get(f"/jobs/{two}").json()["state"] == "expired"
    assert not printed


def test_two_sided_by_hand(server, tmp_path):
    _, client, printed = server
    me = paired(client)
    reply = send(me, pdf(tmp_path / "a.pdf", 5), duplex="long", by_hand="true", copies="2").json()
    assert reply["status"] == "flip" and reply["sheets"] == 6 and "page of a book" in reply["instructions"]
    pages, opts = printed[0]
    assert pages == [1, 3, 5, 1, 3, 5] and opts.copies == 1 and opts.duplex == "one"
    assert me.post(f"/waiting/{reply['id']}/continue").json()["status"] == "sent"
    pages, _ = printed[1]
    assert len(pages) == 6 and [pages[0], pages[1], pages[3], pages[4]] == [2, 4, 2, 4]
    assert me.post(f"/waiting/{reply['id']}/continue").status_code == 404     # not twice


def test_reverse_backs_and_page_range(server, tmp_path):
    cfg, client, printed = server
    cfg.set(flip_reverse=["L310"])
    me = paired(client)
    reply = send(me, pdf(tmp_path / "a.pdf", 6), duplex="short", by_hand="true", pages="2-5").json()
    assert "other end of the paper" in reply["instructions"]
    me.post(f"/waiting/{reply['id']}/continue")
    assert printed[0][0] == [2, 4] and printed[1][0] == [5, 3]


def test_one_page_needs_no_turning(server, tmp_path):
    _, client, printed = server
    reply = send(paired(client), pdf(tmp_path / "a.pdf", 1), duplex="long", by_hand="true").json()
    assert reply["status"] == "sent" and printed[0][1].duplex == ""


def test_held_and_by_hand_together(server, tmp_path):
    _, client, printed = server
    me = paired(client)
    send(me, pdf(tmp_path / "a.pdf", 2), duplex="long", by_hand="true", hold="true")
    done = me.post("/waiting/release", data={"code": waiting.release_code("L310")}).json()["jobs"][0]
    assert done["status"] == "flip" and len(printed) == 1
    assert me.post(f"/waiting/{done['id']}/continue").status_code == 200 and len(printed) == 2


def test_the_same_job_prints_once(server, tmp_path):
    _, client, printed = server
    me = paired(client)
    path = pdf(tmp_path / "a.pdf", 1)
    first = send(me, path, job_id="abcdefgh12345678").json()
    again = send(me, path, job_id="abcdefgh12345678").json()
    assert first == again and len(printed) == 1


def test_a_job_that_failed_may_be_sent_again(server, tmp_path, monkeypatch):
    _, client, printed = server
    me = paired(client)
    path = pdf(tmp_path / "a.pdf", 1)
    good = printing.print_file

    def broken(src, opts):
        raise printing.PrintError("no ink")
    monkeypatch.setattr(printing, "print_file", broken)
    assert send(me, path, job_id="abcdefgh12345678").status_code == 500
    monkeypatch.setattr(printing, "print_file", good)
    assert send(me, path, job_id="abcdefgh12345678").status_code == 200 and len(printed) == 1


def test_ready_and_problem_come_from_the_print_system(server, tmp_path, monkeypatch):
    _, client, _ = server
    me = paired(client)
    job = send(me, pdf(tmp_path / "a.pdf", 1)).json()["id"]
    answers = iter([("problem", "is out of paper"), ("done", "")])
    monkeypatch.setattr(printers, "job_state", lambda name, tag, spooled=(): next(answers))
    monkeypatch.setattr(waiting, "CHECK_EVERY", 0)
    assert me.get(f"/jobs/{job}").json()["message"] == "is out of paper"
    assert me.get(f"/jobs/{job}").json()["state"] == "done"
    assert paired(client).get(f"/jobs/{job}").status_code == 404


# ---------- the sending side ----------
HOME = cl.Server("Home", "home:8631", "t")


def test_kept_while_the_server_is_off_and_sent_later(tmp_path, monkeypatch):
    cfg = cl.ClientConfig()
    cfg.add(HOME)
    path = pdf(tmp_path / "a.pdf", 1)

    def off(server):
        raise cl.Unreachable("off")
    monkeypatch.setattr(cl, "features", off)
    assert sending.send(HOME, path)["status"] == "waiting"
    path.unlink()                                   # the copy is what gets sent
    assert sending.flush(cfg) == [] and len(sending.outbox()) == 1

    sent = []
    monkeypatch.setattr(cl, "features", lambda s: {"once", "hold", "flip"})
    monkeypatch.setattr(cl, "print_file", lambda s, p, **kw: sent.append(kw["job_id"]) or
                        {"status": "sent", "id": kw["job_id"], "file": p.name, "printer": "L310"})
    assert sending.flush(cfg)[0][2] is True
    assert len(sent) == 1 and sending.outbox() == []


def test_an_old_server_is_never_sent_a_job_to_flip(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "features", lambda s: set())
    monkeypatch.setattr(cl, "print_file", lambda *a, **k: pytest.fail("sent"))
    with pytest.raises(cl.ClientError):
        sending.send(HOME, pdf(tmp_path / "a.pdf", 1), duplex="hand-long")


# ---------- with the paper saver ----------
def test_two_sided_by_hand_splits_what_the_paper_saver_made(server, tmp_path):
    _, client, printed = server
    me = paired(client)
    reply = send(me, pdf(tmp_path / "a.pdf", 8), duplex="long", by_hand="true", nup="2").json()
    # 8 pages, 2 on a side -> 4 sides -> 2 sheets; printed one-sided without the saver: 8 sheets on 4
    assert reply["status"] == "flip" and reply["sheets"] == 2 and reply["sheets_saved"] == 2
    assert len(printed[0][0]) == 2 and printed[0][1].nup == 1
    me.post(f"/waiting/{reply['id']}/continue")
    assert len(printed[1][0]) == 2 and printed[1][1].nup == 1


def test_a_held_job_keeps_its_paper_saver_settings(server, tmp_path):
    _, client, printed = server
    me = paired(client)
    reply = send(me, pdf(tmp_path / "a.pdf", 4), hold="true", nup="4").json()
    assert reply["status"] == "held" and reply["sheets_saved"] == 0
    me.post("/waiting/release", data={"code": waiting.release_code("L310")})
    assert printed[0][1].nup == 4


def test_a_printer_problem_after_the_first_side_is_told_with_the_turn_over_steps(server, tmp_path, monkeypatch):
    _, client, _ = server
    me = paired(client)
    monkeypatch.setattr(printers, "problem", lambda name: "is out of paper")
    reply = send(me, pdf(tmp_path / "a.pdf", 4), duplex="long", by_hand="true").json()
    assert reply["status"] == "flip"
    assert reply["instructions"].startswith("⚠ Not printed yet: L310 is out of paper.")
    assert me.get("/waiting").json()["jobs"][0]["instructions"] == reply["instructions"]


def test_a_job_kept_with_hold_on_is_sent_to_print(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(cl, "features", lambda s: {"once", "hold"})
    monkeypatch.setattr(cl, "print_file", lambda server, path, job_id="", **o: sent.append(o) or {"status": "sent"})
    sending._deliver(HOME, pdf(tmp_path / "a.pdf", 1), "x", {"hold": True, "duplex": ""})
    assert sent == [{"duplex": ""}]
