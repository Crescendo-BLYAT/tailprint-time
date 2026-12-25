"""The desktop look, shared with Attendance Time: a soft page, white (or near-black) rounded cards, pill buttons,
a sidebar with the neon sign and icon tiles. Importing this module restyles CustomTkinter's defaults, so plain
widgets come out right without saying anything about colour."""
import customtkinter as ctk
from PIL import Image, ImageDraw

from . import __version__
from .paths import asset
from .util import IS_MAC, IS_WIN

PAGE = ("#F4F4FB", "#000000")
CARD = ("#FFFFFF", "#18181D")
TEXT = ("#14141C", "#F5F5F8")
SUB = ("#5F606E", "#A5A6B3")
LINE = ("#E9E9F1", "#2A2A32")
FIELD = ("#F4F4FB", "#101014")
BLUE = ("#0A74B8", "#43B9F7")
GOOD = ("#1A7A43", "#5FD68C")

# button styles, to pass as **QUIET. Without one, a button is the soft blue of a small action.
SOFT = dict(fg_color=("#E6EFFC", "#1E2230"), hover_color=("#D6E5FA", "#2A3046"), text_color=BLUE)
QUIET = dict(fg_color=("#E6E7F1", "#2B2B34"), hover_color=("#DADBE8", "#383843"), text_color=TEXT)
WARN = dict(fg_color=("#FDEBE2", "#3A2018"), hover_color=("#F9DCCD", "#4C2A1F"), text_color=("#B0430C", "#FFA06B"))

TILES = {"blue": ((25, 205, 242), (42, 114, 255)), "hot": ((255, 147, 64), (255, 80, 121)),
         "green": ((61, 220, 151), (18, 165, 140))}
_TINT = ((226, 238, 251, 255), (29, 48, 64, 255))      # an unselected tile: light, dark
_ON_TINT = ((20, 66, 95, 255), (197, 230, 251, 255))


def _apply():
    t = ctk.ThemeManager.theme

    def style(widget, **values):
        t.setdefault(widget, {}).update({k: list(v) if isinstance(v, tuple) else v for k, v in values.items()})

    style("CTk", fg_color=PAGE)
    style("CTkToplevel", fg_color=PAGE)
    style("CTkFrame", corner_radius=22, fg_color=CARD, top_fg_color=CARD, border_color=LINE)
    style("CTkLabel", text_color=TEXT)
    style("CTkButton", corner_radius=17, **SOFT, text_color_disabled=SUB)
    style("CTkEntry", corner_radius=14, border_width=0, fg_color=FIELD, text_color=TEXT,
          placeholder_text_color=SUB)
    style("CTkOptionMenu", corner_radius=14, fg_color=("#E9E9F3", "#26262E"), button_color=("#E9E9F3", "#26262E"),
          button_hover_color=("#DADBE8", "#383843"), text_color=TEXT)
    style("DropdownMenu", fg_color=CARD, hover_color=("#E6EFFC", "#2A3046"), text_color=TEXT)
    style("CTkSwitch", fg_color=("#B4B5C4", "#5A5B68"), progress_color=("#2FD072", "#2FD072"),
          button_color=("#FFFFFF", "#FFFFFF"), button_hover_color=("#F0F0F5", "#F0F0F5"), text_color=TEXT)
    style("CTkRadioButton", fg_color=("#2A72FF", "#2A72FF"), hover_color=("#2A72FF", "#2A72FF"),
          border_color=("#B4B5C4", "#5A5B68"), text_color=TEXT)
    style("CTkCheckBox", fg_color=("#2A72FF", "#2A72FF"), hover_color=("#2A72FF", "#2A72FF"), text_color=TEXT)
    style("CTkTextbox", corner_radius=22, border_width=0, fg_color=CARD, text_color=TEXT)
    if IS_WIN:
        style("CTkFont", family="Segoe UI")


_apply()


def _draw_switch(self, no_color_updates=False):
    """CustomTkinter's knob is as tall as the track and forms its end, so a white one vanishes on a white card.
    Here the whole pill takes the track's colour and a smaller white knob sits inside it."""
    _switch_draw(self, no_color_updates)
    on = bool(self._check_state)
    track = self._apply_appearance_mode(self._progress_color if on else self._fg_color)
    self._canvas.itemconfig("slider_parts", fill=track, outline=track)
    radius = self._apply_widget_scaling(self._switch_height) // 2
    x = self._apply_widget_scaling(self._switch_width) - radius if on else radius
    knob = max(2, int(radius - self._apply_widget_scaling(3)))
    self._canvas.delete("knob")
    for angle in (0, 180):
        self._canvas.create_aa_circle(int(x), int(radius), knob, angle=angle, fill="#FFFFFF", tags="knob",
                                      anchor="center")


_switch_draw = ctk.CTkSwitch._draw
ctk.CTkSwitch._draw = _draw_switch
ctk.CTkSwitch._on_enter = ctk.CTkSwitch._on_leave = lambda self, event=None: None   # they would repaint the pill


def font(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


# ---------------------------------------------------------------- pictures (drawn large, so sharp on 3K)
def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius, fill=255)
    img = img.convert("RGBA")
    img.putalpha(mask)
    return img


def _gradient(w: int, h: int, start, end) -> Image.Image:
    ramp = Image.new("RGB", (2, 2))
    mid = tuple((a + b) // 2 for a, b in zip(start, end))
    ramp.putdata([start, mid, mid, end])
    return ramp.resize((w, h), Image.BILINEAR).convert("RGBA")


# line icons on a 24x24 grid: ("l", points...), ("r", box, radius), ("c", box)
_ICONS = {
    "status": [("l", (3, 12), (7, 12), (10, 4), (14, 20), (17, 12), (21, 12))],
    "printer": [("l", (7, 9), (7, 3), (17, 3), (17, 9)), ("l", (7, 18), (4, 18), (4, 11), (20, 11), (20, 18), (17, 18)),
                ("r", (7, 14, 17, 21), 1)],
    "phone": [("r", (7, 3, 17, 21), 2.5), ("l", (11, 18), (13, 18))],
    "guest": [("c", (5.5, 4.5, 12.5, 11.5)), ("l", (3, 20), (4, 16), (6.5, 14.5), (11.5, 14.5), (14, 16), (15, 20)),
              ("l", (18, 8), (18, 14)), ("l", (15, 11), (21, 11))],
    "list": [("r", (5, 4, 19, 21), 2), ("r", (9, 3, 15, 6), 1), ("l", (8.5, 11), (15.5, 11)),
             ("l", (8.5, 15), (13.5, 15))],
    "sliders": [("l", (4, 7), (13, 7)), ("l", (19, 7), (20, 7)), ("l", (4, 17), (7, 17)), ("l", (13, 17), (20, 17)),
                ("c", (13.5, 4.5, 18.5, 9.5)), ("c", (7.5, 14.5, 12.5, 19.5))],
    "heart": [("l", (12, 20), (6, 15), (4, 11.5), (4, 8), (5.5, 5.5), (8, 4.5), (10.5, 5), (12, 6.5), (13.5, 5),
               (16, 4.5), (18.5, 5.5), (20, 8), (20, 11.5), (18, 15), (12, 20))],
    "clock": [("c", (4, 4, 20, 20)), ("l", (12, 7.5), (12, 12), (15.5, 14))],
    "file": [("l", (6, 3), (14, 3), (18, 7), (18, 21), (6, 21), (6, 3)), ("l", (14, 3), (14, 7), (18, 7))],
    "server": [("r", (4, 4, 20, 11), 2), ("r", (4, 13, 20, 20), 2), ("l", (8, 7.5), (8.5, 7.5)),
               ("l", (8, 16.5), (8.5, 16.5))],
}


def _icon(name: str, side: int, colour) -> Image.Image:
    """The icon alone, `side` pixels square."""
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d, k = ImageDraw.Draw(img), side / 24
    width = round(1.9 * k)
    for shape in _ICONS.get(name, _ICONS["file"]):
        if shape[0] == "l":
            points = [(x * k, y * k) for x, y in shape[1:]]
            d.line(points, fill=colour, width=width, joint="curve")
            for x, y in (points[0], points[-1]):     # round ends
                d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=colour)
        else:
            box = [v * k for v in shape[1]]
            box = (box[0] - width / 2, box[1] - width / 2, box[2] + width / 2, box[3] + width / 2)
            if shape[0] == "c":
                d.ellipse(box, outline=colour, width=width)
            else:
                d.rounded_rectangle(box, shape[2] * k, outline=colour, width=width)
    return img


def _tile_image(name: str, background: Image.Image, colour) -> Image.Image:
    s = background.width
    icon = _icon(name, round(s * 0.6), colour)
    background.alpha_composite(icon, ((s - icon.width) // 2, (s - icon.height) // 2))
    return _rounded(background, round(s * 0.31))


def tile(name: str, size=46, kind="blue") -> ctk.CTkImage:
    """A gradient rounded square with a white icon."""
    img = _tile_image(name, _gradient(size * 6, size * 6, *TILES[kind]), "white")
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def _tint_tile(name: str, size=30) -> ctk.CTkImage:
    light, dark = (_tile_image(name, Image.new("RGBA", (size * 6, size * 6), bg), fg)
                   for bg, fg in zip(_TINT, _ON_TINT))
    return ctk.CTkImage(light_image=light, dark_image=dark, size=(size, size))


class GoButton(ctk.CTkLabel):
    """The main action of a page: a cyan-to-blue pill."""

    def __init__(self, master, text: str, command, width=170, height=42):
        pill = _rounded(_gradient(width * 4, height * 4, (20, 189, 240), (40, 102, 255)), height * 2)
        lit = Image.blend(pill, Image.new("RGBA", pill.size, "white"), 0.1)
        lit.putalpha(pill.getchannel("A"))
        self._pill = ctk.CTkImage(light_image=pill, dark_image=pill, size=(width, height))
        self._lit = ctk.CTkImage(light_image=lit, dark_image=lit, size=(width, height))
        super().__init__(master, text=text, image=self._pill, compound="center", text_color="white",
                         font=font(14, True), width=width, height=height, cursor="hand2")
        faded = pill.copy()
        faded.putalpha(pill.getchannel("A").point(lambda a: a * 2 // 5))
        self._faded = ctk.CTkImage(light_image=faded, dark_image=faded, size=(width, height))
        self.enabled = True
        self.bind("<Enter>", lambda e: self.enabled and self.configure(image=self._lit))
        self.bind("<Leave>", lambda e: self.enabled and self.configure(image=self._pill))
        self.bind("<ButtonRelease-1>", lambda e: self.enabled and command())

    def enable(self, on: bool):
        self.enabled = on
        self.configure(image=self._pill if on else self._faded, cursor="hand2" if on else "arrow")


# ---------------------------------------------------------------- page pieces
def header(page, title: str, **grid) -> ctk.CTkFrame:
    """The page title; pack buttons into the returned row with side="right"."""
    row = ctk.CTkFrame(page, fg_color="transparent", height=44)
    row.grid(sticky="ew", padx=24, **grid)
    ctk.CTkLabel(row, text=title, font=font(26, True), height=42).pack(side="left")
    return row


def hero(page, icon: str, **grid):
    """The big card at the top of a Status page. Returns (title label, line under it, state label)."""
    card = ctk.CTkFrame(page)
    card.grid(sticky="ew", padx=24, **grid)
    card.grid_columnconfigure(1, weight=1)
    image = tile(icon, 64)
    ctk.CTkLabel(card, text="", image=image).grid(row=0, column=0, rowspan=2, padx=(20, 18), pady=16)
    title = ctk.CTkLabel(card, text="", font=font(26, True), anchor="w", height=34)
    title.grid(row=0, column=1, sticky="sw")
    line = ctk.CTkLabel(card, text="", text_color=SUB, anchor="w", justify="left", wraplength=400, height=20)
    line.grid(row=1, column=1, sticky="nw")
    state = ctk.CTkLabel(card, text="", font=font(14, True))
    state.grid(row=0, column=2, rowspan=2, padx=22)
    return title, line, state


def section(page, text: str, **grid):
    ctk.CTkLabel(page, text=text, font=font(16, True), height=24, anchor="w").grid(sticky="w", padx=28, **grid)


# ---------------------------------------------------------------- sidebar
_NAV_ICONS = {"status": "status", "printers": "printer", "devices": "phone", "guests": "guest", "activity": "list",
              "settings": "sliders", "about": "heart", "servers": "server", "printing": "file", "system": "printer",
              "waiting": "clock"}


class Sidebar(ctk.CTkFrame):
    """The neon sign, the pages with their icon tiles, and which app this is at the bottom."""

    def __init__(self, app, role: str, nav, show):
        super().__init__(app, width=206, corner_radius=0, fg_color="transparent")
        self.grid_propagate(False)
        self.pack_propagate(False)
        # the whole sign with its brick wall fading out all round (packaging/icons/sign.py), never cropped
        sign = Image.open(asset("sign.png")).convert("RGBA")
        edged = sign.copy()     # on the black page a thin edge, as the cards have, shows the rounded corners
        ImageDraw.Draw(edged).rounded_rectangle((1, 1, sign.width - 2, sign.height - 2), 79,
                                                outline=(41, 41, 48, 255), width=3)
        self._sign = ctk.CTkImage(light_image=sign, dark_image=edged, size=(182, 182))
        ctk.CTkLabel(self, text="", image=self._sign, height=182).pack(padx=(16, 8), pady=(16, 10))
        self.buttons, self._images = {}, {}
        for key, label in nav:
            icon = _NAV_ICONS.get(key, "file")
            self._images[key] = (_tint_tile(icon), tile(icon, 30))
            b = ctk.CTkButton(self, text=label, image=self._images[key][0], anchor="w", height=42, corner_radius=16,
                              fg_color="transparent", text_color=TEXT, hover_color=("#E9E9F3", "#26262E"),
                              font=font(14), command=lambda k=key: show(k))
            b.pack(fill="x", padx=(16, 8), pady=1)
            self.buttons[key] = b
        ctk.CTkLabel(self, text=f"TailPrint {role}\nv{__version__}", text_color=SUB, font=font(12),
                     justify="left", anchor="w").pack(side="bottom", fill="x", padx=(26, 8), pady=(0, 14))

    def select(self, current: str):
        for key, button in self.buttons.items():
            on = key == current
            button.configure(fg_color=CARD if on else "transparent", image=self._images[key][on],
                             font=font(14, on))


__all__ = ["PAGE", "CARD", "TEXT", "SUB", "LINE", "FIELD", "BLUE", "GOOD", "SOFT", "QUIET", "WARN", "IS_MAC",
           "font", "tile", "GoButton", "header", "hero", "section", "Sidebar"]
