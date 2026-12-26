import pytest

pytest.importorskip("customtkinter")

from tailprint import marks  # noqa: E402
from tailprint.paths import asset  # noqa: E402


def test_symbol_becomes_a_drawing():
    assert marks.split("Settings saved ✔") == ("sent", "Settings saved")
    assert marks.split("✘ Couldn't send") == ("failed", "Couldn't send")
    assert marks.split("Connecting…") == (None, "Connecting…")


def test_every_drawing_is_there():
    for name in marks.SYMBOLS.values():
        assert asset(f"marks/{name}.png").is_file()
