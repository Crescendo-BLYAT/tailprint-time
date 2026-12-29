"""The "new version" banner at the very top of the Server's and the Client's Status pages, and on Windows the
update page its button opens."""
import os
import re
import threading
import webbrowser

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import __version__, client, update_notify, updates
from .paths import asset
from .theme import SUB, GoButton, header
from .ui import fixed_window
from .util import IS_WIN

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


class Download:
    """The download of the new installer. It lives outside the window, so closing that doesn't stop it."""
    state = ""          # "", "running" or "failed"
    percent = 0

    @classmethod
    def start(cls, release):
        if cls.state == "running":
            return
        cls.state, cls.percent = "running", 0

        def work():
            try:
                updates.fetch(release, lambda p: setattr(cls, "percent", p))
                cls.state = ""
            except Exception:
                cls.state = "failed"
        threading.Thread(target=work, daemon=True).start()


def plain(notes: str) -> list:
    """Release notes as (line, is a heading): the little Markdown the changelog uses, made readable."""
    lines = []
    for line in notes.replace("\r", "").split("\n"):
        heading = bool(re.match(r"\s*(#+ .*|\*\*[^*]+\*\*\s*$)", line))
        line = re.sub(r"\*\*|`|^\s*#+ ", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        if re.match(r"\s+\S", line) and lines and lines[-1][0]:     # a wrapped line belongs to the one above
            lines[-1] = (f"{lines[-1][0]} {line.strip()}", lines[-1][1])
        else:
            lines.append((re.sub(r"^- ", "•  ", line), heading))
    return lines


def open_update(app):
    """What changed in every version missed, and one button: Download, then Install."""
    old = getattr(app, "_update_window", None)
    if old is not None and old.winfo_exists():
        old.lift()
        return
    win = app._update_window = ctk.CTkToplevel(app)
    win.title("Update TailPrint Time")
    fixed_window(win, 520, 600)
    win.transient(app)
    win.grid_columnconfigure(0, weight=1)
    win.grid_rowconfigure(2, weight=1)
    header(win, "Update", row=0, column=0, pady=(14, 0))
    under = ctk.CTkLabel(win, text=f"You have {__version__}.", text_color=SUB, anchor="w")
    under.grid(row=1, column=0, sticky="w", padx=24)

    box = ctk.CTkTextbox(win, font=ctk.CTkFont(size=13), wrap="word", activate_scrollbars=False, corner_radius=18)
    box.grid(row=2, column=0, sticky="nsew", padx=24, pady=10)
    bar = ctk.CTkProgressBar(win)
    bar.grid(row=3, column=0, sticky="ew", padx=24)
    bar.grid_remove()
    note = ctk.CTkLabel(win, text="", text_color=SUB, wraplength=460, height=20)
    note.grid(row=4, column=0, padx=24, pady=(4, 0))
    found = {"releases": None, "error": False}

    def load():
        found["releases"], found["error"] = None, False

        def work():
            try:
                found["releases"] = updates.missed()
            except Exception:
                found["error"] = True
        threading.Thread(target=work, daemon=True).start()

    def write(releases):
        text = box._textbox       # CTkTextbox refuses fonts in its tags
        scale = box._apply_widget_scaling
        text.tag_config("version", font=("Segoe UI", -round(scale(17)), "bold"), spacing1=6)
        text.tag_config("head", font=("Segoe UI", -round(scale(13)), "bold"))
        box.configure(state="normal")
        box.delete("1.0", "end")
        for r in releases:
            text.insert("end", f"Version {r.version}   {r.date}\n", "version")
            for line, heading in plain(r.notes):
                text.insert("end", line + "\n", "head" if heading else ())
            text.insert("end", "\n")
        box.configure(state="disabled")

    ready = {"version": "", "whole": False}

    def press():
        releases = found["releases"]
        if found["error"]:
            load()
        elif not releases:
            win.destroy()
        elif not releases[0].url:
            webbrowser.open(updates.PAGE)
        elif not ready["whole"]:
            Download.start(releases[0])
        elif not updates.whole(releases[0]):      # checked again right before it runs
            ready["whole"] = False
            Download.state = "failed"
        else:
            try:
                os.startfile(updates.installer(releases[0]))    # Windows asks for permission; setup closes the app
            except OSError:
                note.configure(text="The installer was not started. Press Install to try again.")

    button = GoButton(win, "Download", press, width=240)
    button.grid(row=5, column=0, pady=(6, 16))
    shown = {"state": None}

    def refresh():
        if not win.winfo_exists():
            return
        releases, running = found["releases"], Download.state == "running"
        if releases and ready["version"] != releases[0].version:
            write(releases)
            under.configure(text=f"Version {releases[0].version} is out. You have {__version__}.")
            ready["version"], ready["whole"] = releases[0].version, updates.whole(releases[0])
        now = (releases is None, found["error"], Download.state, Download.percent)
        if now != shown["state"]:
            if shown["state"] and shown["state"][2] == "running" and not running and releases:
                ready["whole"] = updates.whole(releases[0])
            shown["state"] = now
            words = ""
            if found["error"]:
                label, words = "Try again", "Couldn't reach GitHub. Check the internet connection."
            elif releases is None:
                label = "Looking…"
            elif not releases:
                label, words = "Close", "You have the newest version."
            elif not releases[0].url:
                label = "Open the Releases page"
            elif running:
                label = f"Downloading {Download.percent}%"
            elif ready["whole"]:
                label, words = "Install", "Windows asks for permission, and TailPrint closes while it updates."
            elif Download.state == "failed":
                label, words = "Try again", "The download didn't arrive whole."
            else:
                label = "Download"
            button.configure(text=label)
            button.enable(not running and (releases is not None or found["error"]))
            note.configure(text=words)
            if running:
                bar.set(Download.percent / 100)
                bar.grid()
            else:
                bar.grid_remove()
        win.after(200, refresh)

    load()
    refresh()
    win.after(100, win.lift)
    # CustomTkinter puts its own icon on a new window after 200 ms, so ours goes on later
    win.after(300, lambda: win.iconbitmap(str(asset("icon.ico"))))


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
                      command=self._get).grid(row=0, column=2, rowspan=2, padx=14)
        self._latest, self._shown, self._said = updates.known(), "", ""
        self._ask()
        self._refresh()

    def _tell(self, version):
        app = self.winfo_toplevel()
        tray = getattr(app, "tray", None) if getattr(app, "tray_ok", False) else None
        update_notify.announce(version, tray.notify if tray else None)

    def _get(self):
        if IS_WIN:
            open_update(self.winfo_toplevel())
        else:
            webbrowser.open(updates.PAGE)

    def _ask(self):
        # every hour; updates.check() itself goes to GitHub only once a day
        def work():
            updates.check()
        threading.Thread(target=work, daemon=True).start()
        self.after(60 * 60 * 1000, self._ask)

    def _hear(self):
        # a server we print to knows of a newer release: show it now
        said = client.server_latest
        if said and said != self._said:
            self._said = said
            updates.hear(said)

    def _refresh(self):
        self._hear()
        self._latest = updates.known()     # a check made anywhere else shows here too
        if self._latest != self._shown:
            self._shown = self._latest
            if self._latest:
                self.text.configure(text=f"Version {self._latest} is out")
                self.grid()
                self._tell(self._latest)
            else:
                self.grid_remove()
                if IS_WIN and Download.state != "running":
                    updates.tidy()      # installed: the downloaded setup has done its job
        self.after(2000, self._refresh)
