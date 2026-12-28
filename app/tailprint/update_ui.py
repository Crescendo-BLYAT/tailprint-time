"""The "new version" banner at the very top of the Server's and the Client's Status pages."""
import threading
import webbrowser

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import __version__, client, updates

# the same pastel red in light and dark mode, with dark text on it
_PINK, _EDGE, _INK, _BUTTON, _BUTTON_OVER = "#FFD1D4", "#F29BA0", "#4E0A10", "#B3261E", "#8F1D17"


def _warning_sign(size=44) -> ctk.CTkImage:
    """Our own warning sign, the same shapes as Android's ic_warning.xml, on a 100 x 100 grid."""
    k = size * 8 / 100
    img = Image.new("RGBA", (size * 8, size * 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    edge = [(50 * k, 10 * k), (93 * k, 86 * k), (7 * k, 86 * k)]
    for colour, width in (("#7A3D00", 15), ("#FFD21F", 7)):     # a dark rim, so it stands off the red
        d.line(edge + edge[:2], fill=colour, width=round(width * k), joint="curve")
        if width == 7:
            d.polygon(edge, fill=colour)
    ink = "#24150C"
    d.ellipse((43 * k, 32 * k, 57 * k, 46 * k), fill=ink)       # the mark: a tapering stroke and its dot
    d.polygon([(43 * k, 39 * k), (57 * k, 39 * k), (53.5 * k, 62 * k), (46.5 * k, 62 * k)], fill=ink)
    d.ellipse((46.5 * k, 58.5 * k, 53.5 * k, 65.5 * k), fill=ink)
    d.ellipse((43.5 * k, 68.5 * k, 56.5 * k, 81.5 * k), fill=ink)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


class UpdateBanner(ctk.CTkFrame):
    """Goes in row 0 of a page and takes no room until there is a newer release."""

    def __init__(self, page):
        super().__init__(page, fg_color=_PINK, corner_radius=18, border_width=2, border_color=_EDGE)
        self.grid(row=0, column=0, sticky="ew", padx=24, pady=(12, 0))
        self.grid_remove()
        self.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self, text="", image=_warning_sign()).grid(row=0, column=0, rowspan=2, padx=(16, 14), pady=10)
        self.text = ctk.CTkLabel(self, text="", text_color=_INK, font=ctk.CTkFont(size=16, weight="bold"),
                                 anchor="w", height=22)
        self.text.grid(row=0, column=1, sticky="sw")
        ctk.CTkLabel(self, text=f"You have {__version__}.", text_color=_INK, font=ctk.CTkFont(size=13),
                     anchor="w", height=18).grid(row=1, column=1, sticky="nw")
        ctk.CTkButton(self, text="Get the update", width=130, height=34, corner_radius=17, fg_color=_BUTTON,
                      hover_color=_BUTTON_OVER, text_color="#FFFFFF", font=ctk.CTkFont(size=14, weight="bold"),
                      command=lambda: webbrowser.open(updates.PAGE)).grid(row=0, column=2, rowspan=2, padx=14)
        self._latest, self._shown, self._said = updates.known(), "", ""
        self._ask()
        self._refresh()

    def _ask(self):
        # every hour; updates.check() itself goes to GitHub only once a day
        def work():
            self._latest = updates.check()
        threading.Thread(target=work, daemon=True).start()
        self.after(60 * 60 * 1000, self._ask)

    def _hear(self):
        # a server we print to knows of a newer release: confirm it with GitHub now, not tomorrow
        said = client.server_latest
        if said and said != self._said:
            self._said = said
            def work():
                self._latest = updates.heard(said)
            threading.Thread(target=work, daemon=True).start()

    def _refresh(self):
        self._hear()
        if self._latest != self._shown:
            self._shown = self._latest
            if self._latest:
                self.text.configure(text=f"Version {self._latest} is out")
                self.grid()
            else:
                self.grid_remove()
        self.after(2000, self._refresh)
