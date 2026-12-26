"""The "new version" banner at the very top of the Server's and the Client's Status pages."""
import threading
import webbrowser

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import __version__, updates

# the same pastel red in light and dark mode, with dark text on it
_PINK, _INK, _BUTTON, _BUTTON_OVER = "#FFC7C9", "#4E0A10", "#B3261E", "#8F1D17"


def _warning_sign(size=30) -> ctk.CTkImage:
    """⚠️ drawn here: Tk shows the character itself as a thin black outline."""
    s = size * 8
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    edge = [(s * 0.5, s * 0.09), (s * 0.95, s * 0.89), (s * 0.05, s * 0.89)]
    d.line(edge + edge[:2], fill="#FFC21A", width=round(s * 0.1), joint="curve")
    d.polygon(edge, fill="#FFC21A")
    d.rounded_rectangle((s * 0.45, s * 0.35, s * 0.55, s * 0.65), s * 0.05, fill="#3A2400")
    d.ellipse((s * 0.44, s * 0.70, s * 0.56, s * 0.82), fill="#3A2400")
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


class UpdateBanner(ctk.CTkFrame):
    """Goes in row 0 of a page and takes no room until there is a newer release."""

    def __init__(self, page):
        super().__init__(page, fg_color=_PINK, corner_radius=18)
        self.grid(row=0, column=0, sticky="ew", padx=24, pady=(12, 0))
        self.grid_remove()
        self.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self, text="", image=_warning_sign()).grid(row=0, column=0, padx=(16, 12), pady=8)
        self.text = ctk.CTkLabel(self, text="", text_color=_INK, font=ctk.CTkFont(size=15, weight="bold"),
                                 anchor="w")
        self.text.grid(row=0, column=1, sticky="w")
        ctk.CTkButton(self, text="Get the update", width=130, height=34, corner_radius=17, fg_color=_BUTTON,
                      hover_color=_BUTTON_OVER, text_color="#FFFFFF", font=ctk.CTkFont(size=14, weight="bold"),
                      command=lambda: webbrowser.open(updates.PAGE)).grid(row=0, column=2, padx=12)
        self._latest, self._shown = updates.known(), ""
        self._ask()
        self._refresh()

    def _ask(self):
        # every hour; updates.check() itself goes to GitHub only once a day
        def work():
            self._latest = updates.check()
        threading.Thread(target=work, daemon=True).start()
        self.after(60 * 60 * 1000, self._ask)

    def _refresh(self):
        if self._latest != self._shown:
            self._shown = self._latest
            if self._latest:
                self.text.configure(text=f"New version {self._latest} is out (you have {__version__})")
                self.grid()
            else:
                self.grid_remove()
        self.after(2000, self._refresh)
