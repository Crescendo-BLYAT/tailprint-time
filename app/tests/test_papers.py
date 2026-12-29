import importlib.util
import re
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

from tailprint import papers, printing

ROOT = Path(__file__).resolve().parents[2]
NAMES = [name for name, *_ in papers.PAPERS]


def backend():
    loader = SourceFileLoader("cups_backend", str(ROOT / "app/packaging/linux/cups/tailprint"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def test_sizes():
    assert papers.size_of("A3") == (297, 420)
    assert papers.size_of("330x215.9mm") == (215.9, 330)
    for junk in ("", "huge", "1x1mm", "9999x9999mm"):
        assert papers.size_of(junk) is None
    for name, (w, h) in papers.SIZES_MM.items():
        assert papers.size_of(papers.name_for((h, w))) == pytest.approx((w, h), abs=papers.TOLERANCE_MM), name


@pytest.mark.parametrize("windows,asked,expected", [
    (True, "a4", "paperkind=9"), (True, "297x420mm", "paperkind=8"), (True, "210x330mm", "paperkind=120"),
    (False, "a4", "media=A4"), (False, "a3", "media=A3"), (True, "", "")])
def test_resolve(monkeypatch, windows, asked, expected):
    monkeypatch.setattr(papers, "IS_WIN", windows)
    monkeypatch.setattr(papers, "windows_sizes", lambda p: [(9, (210, 297)), (8, (297, 420)), (120, (210, 330))])
    monkeypatch.setattr(papers, "run", lambda *a, **k: "PageSize/Media Size: *A4 A3 Letter\nDuplex/Sides: *None\n")
    assert papers.resolve("P", asked) == (expected, "")


def test_resolve_size_the_printer_lacks(monkeypatch):
    monkeypatch.setattr(papers, "IS_WIN", True)
    monkeypatch.setattr(papers, "windows_sizes", lambda p: [(9, (210, 297))])
    option, note = papers.resolve("L310", "a3")
    assert option == "" and "L310 has no A3 paper" in note
    monkeypatch.setattr(papers, "IS_WIN", False)
    monkeypatch.setattr(papers, "run", lambda *a, **k: "PageSize/Media Size: *A4 Custom.WIDTHxHEIGHT\n")
    assert papers.resolve("P", "a3") == ("media=Custom.297x420mm", "")


def test_resolve_silent_printer(monkeypatch):
    monkeypatch.setattr(papers, "IS_WIN", False)
    monkeypatch.setattr(papers, "run", lambda *a, **k: "")
    assert papers.resolve("P", "env-dl") == ("media=EnvDL", "")


def test_unsupported_size_is_shrunk_and_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(printing, "IS_WIN", True)
    monkeypatch.setattr(papers, "resolve", lambda p, s: ("", "no such paper"))
    monkeypatch.setattr(printing, "sumatra_path", lambda: "sumatra")
    ran = []
    monkeypatch.setattr(printing, "run", lambda cmd, **k: ran.append(cmd))
    opts = printing.Options(printer="P", paper="a3", scale="none")
    assert printing.print_file(tmp_path / "a.pdf", opts) == "no such paper"
    assert ran[0][ran[0].index("-print-settings") + 1].startswith("shrink,")


def test_from_pdf(tmp_path):
    pdf = tmp_path / "job.pdf"
    pdf.write_bytes(b"%PDF-1.7\n<< /Type /Page /MediaBox [0 0 841.92 1190.55] >>\n")
    assert papers.from_pdf(pdf) == "a3"
    pdf.write_bytes(b"/MediaBox[0 0 935.43 595.28]")  # F4, landscape
    assert papers.from_pdf(pdf) == "f4"
    pdf.write_bytes(b"no page here")
    assert papers.from_pdf(pdf) == ""


def test_every_menu_has_the_same_list():
    web = (ROOT / "app/tailprint/assets/web.html").read_text(encoding="utf-8")
    select = re.search(r'<select id="paper">.*?</select>', web)[0]
    assert re.findall(r'value="([^"]+)"', select) == NAMES
    ios = (ROOT / "ios/Shared/PrintView.swift").read_text(encoding="utf-8")
    assert re.findall(r'^    \("([\w-]+)", ".*"\),$', ios, re.M) == NAMES
    kotlin = (ROOT / "android/app/src/main/java/com/crescendotime/tailprinttime/Papers.kt").read_text(encoding="utf-8")
    rows = re.findall(r'Paper\("([\w-]+)", ".*?", ([\d.]+), ([\d.]+)', kotlin)
    assert [(n, (float(w), float(h))) for n, w, h in rows] == list(papers.SIZES_MM.items())


def test_linux_print_dialog():
    ppd = (ROOT / "app/packaging/linux/cups/tailprint.ppd").read_text(encoding="latin-1")
    cups = backend()
    for name, _, w, h, keyword in papers.PAPERS:
        assert f"*PageSize {keyword}/" in ppd
        assert cups.want_paper({"PageSize": keyword}) == name
    assert cups.want_paper({"media": "Custom.210x330mm"}) == "210.0x330.0mm"
    assert cups.want_paper({"media": "iso_a3_297x420mm"}) == "297.0x420.0mm"
    assert cups.want_paper({}) == ""
