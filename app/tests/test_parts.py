import importlib
from pathlib import Path

import pytest
from PIL import Image

from tailprint import background, client, printers, textpdf
from tailprint.printing import Options, PrintError


@pytest.mark.parametrize("module", ["agent", "client_cli", "cups_setup", "mac_print", "server_cli", "service"])
def test_modules_import(module):
    importlib.import_module(f"tailprint.{module}")


def test_pairing_link():
    s = client.parse_pair_link("tailprint://pair?name=My+PC&url=pc.ts.net:8631&token=abc")
    assert (s.name, s.base, s.token) == ("My PC", "http://pc.ts.net:8631", "abc")
    with pytest.raises(client.ClientError):
        client.parse_pair_link("https://example.com")


def test_print_options():
    opts = Options(copies=3, duplex="short", mono=True, paper="A4", pages="1-3, 5")
    assert opts.sumatra_settings("paperkind=9") == "1-3,5,fit,3x,duplexshort,monochrome,paperkind=9"
    assert "page-ranges=1-3,5" in opts.lp_args()
    with pytest.raises(PrintError):
        Options(pages="1; rm").lp_args()


@pytest.mark.parametrize("listing,expected", [
    ("printer P is idle.\n\tDescription: offline-report\n\tAlerts: none", ""),
    ("printer P now printing P-1.\n\tAlerts: offline-report", "is off or not connected"),
    ("printer P now printing P-1.\n\tThe printer may not exist or is unavailable.", "is off or not connected"),
    ("printer P disabled since Friday -", "is paused on the server"),
    ("printer P is idle.\n\tAlerts: media-empty-error", "is out of paper")])
def test_cups_problem(listing, expected):
    assert printers.cups_problem(listing) == expected


@pytest.mark.parametrize("info,expected", [
    ({"status": 3, "error": 0, "jobs": ["Normal"]}, ""),
    ({"offline": True}, "is off or not connected"),
    ({"error": 4}, "is out of paper"),
    ({"status": 1, "jobs": ["Normal", "Paused"]}, "is paused on the server")])
def test_windows_problem(info, expected):
    assert printers.windows_problem(info) == expected


def test_text_becomes_pdf_pages(tmp_path, monkeypatch):
    pages = []
    monkeypatch.setattr(Image.Image, "save", lambda img, out, *a, **kw: pages.extend([img, *kw["append_images"]]))
    src = tmp_path / "a.txt"
    src.write_text("\n".join(["line"] * 100) + "\fsecond part", encoding="utf-8")
    textpdf.make_pdf(src, tmp_path / "a.pdf", "a4", "landscape")
    assert len(pages) >= 3 and pages[0].width > pages[0].height


def test_text_decoding_and_page_limit(tmp_path):
    assert textpdf.decode("héllo".encode("utf-16")) == "héllo"
    assert textpdf.decode(b"caf\xe9") == "café"
    src = tmp_path / "long.txt"
    src.write_text("\n" * 20000 + "x")
    with pytest.raises(ValueError):
        textpdf.make_pdf(src, tmp_path / "long.pdf")


def test_only_one_app_holds_the_lock():
    held = background.lock_app()
    assert held and background.app_is_open()
    held.close()
    assert not background.app_is_open()


def test_window_shrinks_only_when_the_screen_is_small():
    ui = pytest.importorskip("tailprint.ui")       # needs Tk, which a headless server may not have
    assert ui.fit_scale(1920, 1200) == 1 and ui.fit_scale(1366, 768) == 1
    assert 0.85 < ui.fit_scale(1280, 720) < 1      # a 1080p screen at 150 %


def test_nothing_reloads_the_default_colour_theme():
    # it would undo tailprint.theme, which restyles CustomTkinter's defaults when it is imported
    sources = (Path(__file__).parents[1] / "tailprint").glob("*.py")
    assert [p.name for p in sources if "set_default_color_theme" in p.read_text(encoding="utf-8")] == []
