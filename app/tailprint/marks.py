"""Our drawn icons (docs/design, "Drawn icons") in place of symbols and emoji on screen.

Messages keep their leading or trailing symbol in code, so they still read right in the command line
and can say what kind of news they are; the windows swap the symbol for the drawing here.
"""
import customtkinter as ctk
from PIL import Image, ImageTk

from .paths import asset

SYMBOLS = {"✔": "sent", "✘": "failed", "⚠": "warning", "⏳": "holding", "⏸": "holding", "🌱": "leaf"}
_images = {}
_GAP = 8    # space after a label's drawing, part of the picture so that every line of text starts level


def split(text: str):
    """("sent", "Settings saved") for "Settings saved ✔"; (None, text) when there is no symbol."""
    for symbol, name in SYMBOLS.items():
        if text.startswith(symbol):
            return name, text[len(symbol):].strip()
        if text.endswith(symbol):
            return name, text[:-len(symbol)].strip()
    return None, text


def _drawing(name: str) -> Image.Image:
    if (name, None) not in _images:
        _images[name, None] = Image.open(asset(f"marks/{name}.png")).convert("RGBA")
    return _images[name, None]


def put(label: ctk.CTkLabel, text: str, size: int = 28) -> str:
    """Shows `text` on the label, its symbol drawn. Returns the words the label now holds."""
    name, words = split(text)
    if name is None:
        label.configure(image=None, text=text)
        label._label.configure(image="")    # CustomTkinter keeps the old picture otherwise
        return text
    if (name, size) not in _images:
        drawing = _drawing(name)
        img = Image.new("RGBA", (round(drawing.width * (size + _GAP) / size), drawing.height))
        img.paste(drawing)
        _images[name, size] = ctk.CTkImage(light_image=img, dark_image=img, size=(size + _GAP, size))
    label.configure(image=_images[name, size], compound="left", text=words)
    return words


def fill(box: ctk.CTkTextbox, rows, empty: str, size: int = 20):
    """Rewrites a log: one (symbol, text) row a line, each starting with its drawing."""
    px = round(size * ctk.ScalingTracker.get_widget_scaling(box))
    text = box._textbox
    cache = getattr(text, "_marks", None)
    if cache is None:
        cache = text._marks = {}    # Tk drops a picture nothing else holds
    box.configure(state="normal")
    box.delete("1.0", "end")
    for i, (symbol, line) in enumerate(rows):
        name = SYMBOLS[symbol]
        if (name, px) not in cache:
            cache[name, px] = ImageTk.PhotoImage(_drawing(name).resize((px, px), Image.LANCZOS), master=text)
        if i:
            box.insert("end", "\n")
        text.image_create("end", image=cache[name, px], align="center", padx=2)
        box.insert("end", f" {line}")
    if not rows:
        box.insert("end", empty)
    box.configure(state="disabled")
