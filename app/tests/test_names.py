import pytest
import requests

from tailprint import client
from tailprint.util import clip, ellipsize


def test_a_short_name_is_left_alone():
    assert clip("Epson L310") == "Epson L310"


def test_a_long_name_ends_in_an_ellipsis_and_fits():
    name = "Canon imageRUNNER ADVANCE DX C5870i upstairs by the window"
    assert clip(name, 20) == "Canon imageRUNNER A…"
    assert len(clip(name, 20)) == 20


def test_line_breaks_are_flattened():
    assert clip("two\nlines  here") == "two lines here"


def test_width_is_whatever_the_caller_measures():
    wide = lambda text: sum(2 if c == "W" else 1 for c in text)
    assert ellipsize("WWWWWWWW", 7, wide) == "WWW…"


def test_an_error_names_a_long_server_in_short(monkeypatch):
    def refuse(*args, **kw):
        raise requests.ConnectionError("Connection refused")
    monkeypatch.setattr(client.requests, "request", refuse)
    name = "raspberry-pi-in-the-garage-behind-the-bicycles-and-the-old-paint-tins"
    with pytest.raises(client.Unreachable) as error:
        client.list_printers(client.Server(name, "100.64.0.2:8631", "t"))
    assert clip(name) in str(error.value) and name not in str(error.value)


def test_a_tooltip_stays_on_the_screen():
    from tailprint.ui import tip_place

    screen = (0, 0, 1920, 1040)
    assert tip_place(100, 100, 460, 50, screen) == (112, 118)
    assert tip_place(1900, 1030, 460, 50, screen) == (1460, 968)        # moved left, and above the pointer
    assert tip_place(-1900, 100, 460, 50, (-1920, 0, 0, 1040)) == (-1888, 118)     # a screen to the left
