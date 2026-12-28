"""TailPrint Time Client: a 'set it and forget it' bridge to your TailPrint Time servers.
Main window = sidebar app like the Server. JobDialog = the small 'ask me first' pop-up."""
import platform
import queue
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from tkinter import PhotoImage

import customtkinter as ctk
from PIL import Image

from . import CLIENT_NAME
from . import client as cl
from . import guigc, marks, papers, sending
from .about_ui import build_about
from .client_activity import ActivityLog
from .paths import asset
from .theme import GOOD, QUIET, SUB, WARN, GoButton, Sidebar, header, hero, section, tile
from .ui import NameMenu, Scroll, fixed_window, scroll_keys, short, tip, tip_if_cut
from .update_ui import UpdateBanner
from .util import IS_MAC, IS_WIN, clip, notify, open_path

GREY = SUB
COLORS = {"ok": GOOD, "warn": "#D9A400", "off": SUB, "bad": ("#B0430C", "#FFA06B")}
DUPLEX = {"Single-sided": "", "Two-sided (long edge)": "long", "Two-sided (short edge)": "short",
          "By hand (long edge)": "hand-long", "By hand (short edge)": "hand-short"}
PAPER = {"Printer default": "", **{text: name for name, text, *_ in papers.PAPERS}}
ORIENT = {"Automatic": "", "Portrait": "portrait", "Landscape": "landscape"}
PER_SHEET = {"1 page": 1, "2 pages": 2, "4 pages": 4}


def f(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def _key(mapping, value):
    return next((k for k, v in mapping.items() if v == value), next(iter(mapping)))


def _set_window_icon(win):
    try:
        if IS_WIN:
            win.iconbitmap(str(asset("icon.ico")))
        elif not IS_MAC:
            win._icon_img = PhotoImage(file=str(asset("icon.png")))
            win.iconphoto(True, win._icon_img)
    except Exception:
        pass


class OptionsPanel(ctk.CTkFrame):
    """copies / sides / paper / orientation / black & white / paper saver"""

    def __init__(self, parent, on_change=None):
        super().__init__(parent, fg_color="transparent")
        self.on_change = on_change or (lambda: None)
        self.grid_columnconfigure((1, 3), weight=1)
        ctk.CTkLabel(self, text="Copies").grid(row=0, column=0, padx=(14, 10), pady=(14, 6), sticky="w")
        self.copies = ctk.CTkEntry(self, width=70)
        self.copies.grid(row=0, column=1, sticky="w", pady=(14, 6))
        self.copies.bind("<KeyRelease>", lambda e: self.on_change())
        ctk.CTkLabel(self, text="Sides").grid(row=0, column=2, padx=(24, 10), pady=(14, 6), sticky="w")
        self.duplex = ctk.CTkOptionMenu(self, values=list(DUPLEX), command=lambda _: self.on_change())
        self.duplex.grid(row=0, column=3, sticky="ew", padx=(0, 14), pady=(14, 6))
        ctk.CTkLabel(self, text="Paper").grid(row=1, column=0, padx=(14, 10), pady=6, sticky="w")
        self.paper = ctk.CTkOptionMenu(self, values=list(PAPER), command=lambda _: self.on_change())
        self.paper.grid(row=1, column=1, sticky="ew", pady=6)
        ctk.CTkLabel(self, text="Orientation").grid(row=1, column=2, padx=(24, 10), pady=6, sticky="w")
        self.orient = ctk.CTkOptionMenu(self, values=list(ORIENT), command=lambda _: self.on_change())
        self.orient.grid(row=1, column=3, sticky="ew", padx=(0, 14), pady=6)
        ctk.CTkLabel(self, text="Per sheet").grid(row=2, column=0, padx=(14, 10), pady=6, sticky="w")
        self.nup = ctk.CTkOptionMenu(self, values=list(PER_SHEET), command=lambda _: self.on_change())
        self.nup.grid(row=2, column=1, sticky="ew", pady=6)
        self.skip_blank = ctk.CTkSwitch(self, text="Skip blank pages", command=lambda: self.on_change())
        self.skip_blank.grid(row=2, column=3, sticky="w", pady=6)
        self.mono = ctk.CTkSwitch(self, text="Black & white", command=lambda: self.on_change())
        self.mono.grid(row=3, column=1, columnspan=3, sticky="w", pady=(6, 14))

    def load(self, p: dict):
        self.copies.delete(0, "end")
        self.copies.insert(0, str(p.get("copies", 1)))
        self.duplex.set(_key(DUPLEX, p.get("duplex", "")))
        self.paper.set(_key(PAPER, p.get("paper", "")))
        self.orient.set(_key(ORIENT, p.get("orientation", "")))
        self.nup.set(_key(PER_SHEET, p.get("nup", 1)))
        (self.mono.select if p.get("mono") else self.mono.deselect)()
        (self.skip_blank.select if p.get("skip_blank") else self.skip_blank.deselect)()

    def values(self) -> dict:
        try:
            copies = max(1, min(99, int(self.copies.get() or 1)))
        except ValueError:
            raise cl.ClientError("Copies must be a number")
        return dict(copies=copies, duplex=DUPLEX[self.duplex.get()], mono=bool(self.mono.get()),
                    paper=PAPER[self.paper.get()], orientation=ORIENT[self.orient.get()],
                    nup=PER_SHEET[self.nup.get()], skip_blank=bool(self.skip_blank.get()))


# ====================================================================== main window
class ClientApp(ctk.CTk):
    NAV = [("status", "Status"), ("servers", "Servers"), ("printing", "Printing"), ("waiting", "Waiting"),
           ("system", "Virtual printer" if IS_WIN else "Print menu" if IS_MAC else "System printers"),
           ("activity", "Activity"), ("about", "About")]

    def __init__(self):
        super().__init__()
        guigc.guard(self)
        self.cfg = cl.ClientConfig()
        self.activity = ActivityLog()
        self.q = queue.Queue()
        self.health = {}          # server name -> (ok, text, printer names, default printer)
        self._watched = {}        # server -> the event that ends its live connection
        self._act_stamp = -1
        self._manual_open = False
        self._loading_prefs = False
        self._waiting = []        # (server, job) pairs held by servers or waiting for their back side
        self._ticking = False

        self.title(CLIENT_NAME)
        fixed_window(self)
        self.after(250, lambda: _set_window_icon(self))
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.side = Sidebar(self, "Client", self.NAV, self.show)
        self.side.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.nav_btns = self.side.buttons

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew")
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)
        self.pages = {}
        for key, _ in self.NAV:
            page = ctk.CTkFrame(content, fg_color="transparent")
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        self._build_status(self.pages["status"])
        self._build_servers(self.pages["servers"])
        self._build_printing(self.pages["printing"])
        self._build_waiting(self.pages["waiting"])
        (self._build_vprinter if IS_WIN else self._build_print_menu if IS_MAC else self._build_system)(
            self.pages["system"])
        self._build_activity(self.pages["activity"])
        build_about(self.pages["about"], "Client")

        self.toast_lbl = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=650, text_color=GREY)
        self.toast_lbl.grid(row=1, column=1, sticky="ew", padx=24, pady=(0, 8))
        self.show("status" if self.cfg.servers() else "servers")
        scroll_keys(self)
        self.render_servers()
        self.load_prefs_ui()
        self.check_servers()
        self.after(300, self.poll)
        self.after(30000, self._periodic)
        self.after(2000, self._background)
        if IS_MAC:  # files opened with the app, or dropped on its Dock icon, arrive as events
            self.createcommand("::tk::mac::OpenDocument", self._open_documents)
            self.createcommand("::tk::mac::ReopenApplication", self.deiconify)

    def _open_documents(self, *files):
        cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "tailprint.client_gui_main"]
        subprocess.Popen(cmd + list(files), close_fds=True)

    # ---------------------------------------------------------------- helpers
    def show(self, key):
        self.current = key
        self.pages[key].tkraise()
        self.side.select(key)
        if key == "activity":
            self.render_activity()
        if key == "waiting":
            self.load_waiting()

    def toast(self, text, ms=6000):
        text = marks.put(self.toast_lbl, text)
        self.after(ms, lambda: self.toast_lbl.cget("text") == text and marks.put(self.toast_lbl, ""))

    def _title(self, p, text, sub=None):
        p.grid_columnconfigure(0, weight=1)
        header(p, text, row=0, column=0, pady=(18, 2 if sub else 8))
        if sub:
            ctk.CTkLabel(p, text=sub, text_color=GREY, anchor="w", justify="left", wraplength=620).grid(
                row=1, column=0, sticky="w", padx=24, pady=(0, 8))

    def _background(self):
        """Sends what was kept while a server was off, and hears when prints are ready."""
        if not self._ticking:
            self._ticking = True

            def work():
                try:
                    events = sending.tick()
                except Exception:
                    events = []
                self.q.put(("events", events))
            threading.Thread(target=work, daemon=True).start()
        self.after(10000, self._background)

    def _periodic(self):
        if self.current == "waiting":
            self.load_waiting()
        self.check_servers()
        self.after(30000, self._periodic)

    # ---------------------------------------------------------------- health
    def watch_servers(self, servers):
        """One live connection per saved server, so a server going off or coming back shows by itself."""
        wanted = {(s.url, s.token): s for s in servers}
        for key in [k for k in self._watched if k not in wanted]:
            self._watched.pop(key).set()
        for key, server in wanted.items():
            if key not in self._watched:
                stop = self._watched[key] = threading.Event()
                threading.Thread(target=cl.watch, args=(server, lambda: self.q.put(("changed",)), stop),
                                 daemon=True).start()

    def check_servers(self):
        servers = self.cfg.servers()
        self.watch_servers(servers)

        def work():
            res = {}
            for s in servers:
                try:
                    names, default = cl.list_printers(s)
                    res[s.name] = (True, f"{len(names)} printer(s)", names, default)
                except cl.ClientError as e:
                    res[s.name] = (False, str(e), [], "")
            self.q.put(("health", res))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- status page
    def _build_status(self, p):
        p.grid_columnconfigure(0, weight=1)
        UpdateBanner(p)
        head = header(p, "Status", row=1, column=0, pady=(18, 4))
        ctk.CTkButton(head, text="Refresh", width=100, height=38, corner_radius=19, font=f(14, True),
                      command=self.check_servers, **QUIET).pack(side="right")
        self.status_lbl, self.status_sub, self.dot = hero(p, "server", row=2, column=0, pady=(4, 8))
        self._sub_full = ""      # the line with its names whole, when any of them is cut
        tip(self.status_sub, lambda: self._sub_full)

        section(p, "Printing", row=3, column=0, pady=(2, 4))
        card = ctk.CTkFrame(p)
        card.grid(row=4, column=0, sticky="ew", padx=24)
        card.grid_columnconfigure(1, weight=1)
        self._tiles = (tile("printer"), tile("file", kind="green"))

        def line(row, image, caption, button, page):
            ctk.CTkLabel(card, text="", image=image).grid(row=row, column=0, rowspan=2, padx=(18, 16), pady=12)
            ctk.CTkLabel(card, text=caption, text_color=GREY, anchor="w", font=f(13), height=18).grid(
                row=row, column=1, sticky="sw")
            value = ctk.CTkLabel(card, text="", font=f(16, True), anchor="w", justify="left", wraplength=420,
                                 height=22)
            value.grid(row=row + 1, column=1, sticky="nw")
            ctk.CTkButton(card, text=button, width=90, height=32, command=lambda: self.show(page)).grid(
                row=row, column=2, rowspan=2, padx=18)
            return value

        self.dest_lbl = line(0, self._tiles[0], "Jobs are sent to", "Change", "printing")
        self._dest_full = ""
        tip(self.dest_lbl, lambda: self._dest_full)
        self.sys_lbl = line(2, self._tiles[1],
                            "Virtual printer" if IS_WIN else "Print menu" if IS_MAC else "System printers",
                            "Set up", "system")
        marks.put(self.sys_lbl, "Checking…", size=22)

        p.grid_rowconfigure(5, weight=1)     # keeps the button at the bottom
        GoButton(p, "Print a test page", self.print_test_page).grid(row=6, column=0, sticky="w", padx=24, pady=(6, 2))
        self.saved_lbl = ctk.CTkLabel(p, text="", text_color=GREY, anchor="e")
        self.saved_lbl.grid(row=6, column=0, sticky="e", padx=28, pady=(6, 2))

    def _refresh_status(self):
        servers = self.cfg.servers()
        self._sub_full = ""
        if not servers:
            self.dot.configure(text_color=COLORS["off"], text="●  Off")
            self.status_lbl.configure(text="No server yet")
            self.status_sub.configure(text="Add one in the Servers tab (copy the pairing link from the server).")
        elif not self.health:
            self.dot.configure(text_color=COLORS["warn"], text="●  …")
            self.status_lbl.configure(text="Checking…")
            self.status_sub.configure(text="")
        else:
            ok = [n for n, h in self.health.items() if h[0]]
            bad = [n for n, h in self.health.items() if not h[0]]
            if ok and not bad:
                self.dot.configure(text_color=COLORS["ok"], text="●  On")
                self.status_lbl.configure(text="Connected")
                def line(name):
                    return "  ·  ".join(f"{name(n)}: {self.health[n][1]}" for n in ok)

                text = line(lambda n: clip(n, 24))
                self._sub_full = line(str) if text != line(str) else ""
                self.status_sub.configure(text=text)
            elif ok:
                self.dot.configure(text_color=COLORS["warn"], text="●  Partly")
                self.status_lbl.configure(text="Partly connected")
                cut = ", ".join(clip(n, 24) for n in bad)
                whole = ", ".join(bad)
                self._sub_full = f"Can't reach: {whole} (is Tailscale on?)" if cut != whole else ""
                self.status_sub.configure(text=f"Can't reach: {cut} (is Tailscale on?)")
            else:
                self.dot.configure(text_color=COLORS["bad"], text="●  Off")
                self.status_lbl.configure(text="Can't reach your server")
                self.status_sub.configure(text=self.health[bad[0]][1])
        saved = cl.ClientConfig().data.get("sheets_saved")  # fresh: the tray helper counts too
        marks.put(self.saved_lbl, f"🌱 {cl.saved_text(saved)} with the paper saver" if saved else "")
        # destination
        pr = self.cfg.prefs()
        try:
            s = self.cfg.find(pr["server"] or None)
            h = self.health.get(s.name)
            printer = pr["printer"] or (h[3] if h and h[3] else "default printer")
            text = f"{short(printer, 210, 16, True)}  on  {short(s.name, 160, 16, True)}"
            self._dest_full = f"{printer}  on  {s.name}" if "…" in text else ""
            self.dest_lbl.configure(text=text)
        except cl.ClientError:
            self._dest_full = ""
            self.dest_lbl.configure(text="(add a server first)")

    def print_test_page(self):
        try:
            s = self.cfg.find(self.cfg.prefs()["server"] or None)
        except cl.ClientError as e:
            self.toast(str(e))
            return
        prefs = self.cfg.prefs()
        self.toast("Sending test page…")

        def work():
            try:
                import tempfile
                from . import testpage
                names, default = cl.list_printers(s)
                printer = prefs["printer"] if prefs["printer"] in names else default
                png = Path(tempfile.gettempdir()) / "tailprint_client_test.png"
                testpage.make_png(printer or "(default)", png, via=f"{platform.node()} (client)")
                warning = cl.print_file(s, png, printer=printer).get("warning")
                if warning:
                    self.activity.add("⚠ " + warning, ok=False)
                    self.q.put(("toast", warning))
                    return
                self.activity.add(f"✔ Test page sent to {printer or 'the default printer'} on {s.name}")
                self.q.put(("toast", f"Test page sent to {clip(printer or s.name)} ✔"))
            except cl.ClientError as e:
                self.activity.add(f"✘ Test page failed: {e}", ok=False)
                self.q.put(("toast", f"Test page failed: {e}"))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- servers page
    def _build_servers(self, p):
        self._title(p, "Servers", "The computers that have your printers: a Windows PC, a Linux PC or a Raspberry Pi.")
        p.grid_rowconfigure(2, weight=1)     # many servers move inside this space; "Add a server" stays put
        self.server_box = Scroll(p)
        self.server_box.grid(row=2, column=0, sticky="nsew", padx=24)
        self.server_box.grid_columnconfigure(0, weight=1)

        add = ctk.CTkFrame(p)
        add.grid(row=3, column=0, sticky="ew", padx=24, pady=10)
        add.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(add, text="Add a server", font=f(16, True), anchor="w").grid(row=0, column=0, columnspan=2,
                                                                                  sticky="w", padx=16, pady=(14, 0))
        ctk.CTkLabel(add, text="Paste the pairing link from the server's Status page (Copy pairing link).",
                     text_color=GREY, anchor="w").grid(row=1, column=0, columnspan=2, sticky="w", padx=16)
        self.link_entry = ctk.CTkEntry(add, placeholder_text="tailprint://pair?name=…&url=…&token=…")
        self.link_entry.grid(row=2, column=0, sticky="ew", padx=(16, 8), pady=10)
        ctk.CTkButton(add, text="Add", width=80, command=self.add_from_link).grid(row=2, column=1, padx=(0, 16))
        self.manual_btn = ctk.CTkButton(add, text="＋ Enter details by hand", anchor="w", fg_color="transparent",
                                        command=self.toggle_manual)
        self.manual_btn.grid(row=3, column=0, sticky="w", padx=10, pady=(0, 10))
        self.manual = ctk.CTkFrame(add, fg_color="transparent")
        self.manual.grid_columnconfigure((0, 1, 2, 3), weight=1)
        self.m_name = ctk.CTkEntry(self.manual, placeholder_text="Name (e.g. Laptop)")
        self.m_url = ctk.CTkEntry(self.manual, placeholder_text="Address (host:8631)")
        self.m_local = ctk.CTkEntry(self.manual, placeholder_text="Local IP (optional)")
        self.m_token = ctk.CTkEntry(self.manual, placeholder_text="Token")
        for i, w in enumerate((self.m_name, self.m_url, self.m_local, self.m_token)):
            w.grid(row=0, column=i, sticky="ew", padx=4)
        ctk.CTkButton(self.manual, text="Add", width=70, command=self.add_manual).grid(row=0, column=4, padx=4)

    def toggle_manual(self):
        self._manual_open = not self._manual_open
        if self._manual_open:
            self.manual.grid(row=4, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 14))
            self.manual_btn.configure(text="－ Hide manual entry")
        else:
            self.manual.grid_remove()
            self.manual_btn.configure(text="＋ Enter details by hand")

    def render_servers(self):
        for w in self.server_box.winfo_children():
            w.destroy()
        servers = self.cfg.servers()
        if not servers:
            ctk.CTkLabel(self.server_box, text="No servers yet. Add your first one below.", text_color=GREY).grid(
                pady=16, sticky="w")
        for i, s in enumerate(servers):
            card = ctk.CTkFrame(self.server_box)
            card.grid(row=i, column=0, sticky="ew", pady=5)
            card.grid_columnconfigure(1, weight=1)
            h = self.health.get(s.name)
            color = COLORS["off"] if h is None else (COLORS["ok"] if h[0] else COLORS["bad"])
            ctk.CTkLabel(card, text="●", font=f(20), text_color=color).grid(row=0, column=0, rowspan=2, padx=(16, 8), pady=12)
            shown = short(s.name, 390, 16, True)
            label = ctk.CTkLabel(card, text=shown, font=f(16, True), anchor="w")
            label.grid(row=0, column=1, sticky="sw", pady=(10, 0))
            tip_if_cut(label, s.name, shown)
            sub = s.url + ("" if h is None else f"   ·   {h[1]}")
            ctk.CTkLabel(card, text=sub, text_color=GREY, anchor="w", justify="left", wraplength=420).grid(
                row=1, column=1, sticky="nw", pady=(0, 10))
            ctk.CTkButton(card, text="Test", width=64, command=lambda x=s: self.test_server(x)).grid(row=0, column=2, rowspan=2, padx=4)
            ctk.CTkButton(card, text="Remove", width=76, **WARN,
                          command=lambda x=s: self.remove_server(x)).grid(row=0, column=3, rowspan=2, padx=(4, 16))

    def add_from_link(self):
        try:
            self._verify_and_add(cl.parse_pair_link(self.link_entry.get()))
        except cl.ClientError as e:
            self.toast(f"✘ {e}")

    def add_manual(self):
        name, url, token = self.m_name.get().strip(), self.m_url.get().strip(), self.m_token.get().strip()
        local = self.m_local.get().strip()
        url = url or local          # with no Tailscale there is only the local address
        if not (name and url and token):
            self.toast("Fill in name, address (or local IP) and token.")
            return
        self._verify_and_add(cl.Server(name, url, token, local))

    def _verify_and_add(self, server):
        self.toast(f"Checking {clip(server.name)}…")

        def work():
            try:
                names, default = cl.list_printers(server)
                self.q.put(("added", server, names, default))
            except cl.ClientError as e:
                self.q.put(("toast", f"✘ {e}"))
        threading.Thread(target=work, daemon=True).start()

    def test_server(self, server):
        self.toast(f"Testing {clip(server.name)}…")

        def work():
            try:
                names, _ = cl.list_printers(server)
                self.q.put(("toast", f"✔ {clip(server.name)}: {len(names)} printer(s): {', '.join(clip(n) for n in names)}"))
            except cl.ClientError as e:
                self.q.put(("toast", f"✘ {clip(server.name)}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def remove_server(self, server):
        self.cfg.remove(server.name)
        self.health.pop(server.name, None)
        self.render_servers()
        self.load_prefs_ui()
        self.toast(f"Removed {clip(server.name)}")

    # ---------------------------------------------------------------- printing (defaults) page
    def _build_printing(self, p):
        self._title(p, "Printing", "Where jobs go and how they print. Everything you print to the TailPrint Time "
                                   "printer uses these settings, so set it once and forget it.")
        where = ctk.CTkFrame(p)
        where.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        where.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(where, text="Server").grid(row=0, column=0, padx=(16, 12), pady=(16, 6), sticky="w")
        self.p_server = NameMenu(where, values=["-"], command=self.on_pref_server)
        self.p_server.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=(16, 6))
        ctk.CTkLabel(where, text="Printer").grid(row=1, column=0, padx=(16, 12), pady=(6, 16), sticky="w")
        self.p_printer = NameMenu(where, values=["Server default"], command=lambda _: self.save_prefs())
        self.p_printer.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=(6, 16))

        opts = ctk.CTkFrame(p)
        opts.grid(row=3, column=0, sticky="ew", padx=24, pady=6)
        opts.grid_columnconfigure(0, weight=1)
        self.p_opts = OptionsPanel(opts, on_change=self.save_prefs)
        self.p_opts.grid(row=0, column=0, sticky="ew", padx=8, pady=8)

        ask = ctk.CTkFrame(p)
        ask.grid(row=4, column=0, sticky="ew", padx=24, pady=6)
        self.p_ask = ctk.CTkSwitch(ask, text="Ask me before sending each job (shows a small window)",
                                   command=self.save_prefs)
        self.p_ask.grid(row=0, column=0, columnspan=2, padx=16, pady=14, sticky="w")

        self.p_ready = ctk.CTkSwitch(ask, text="Tell me when my print is ready", command=self.save_notify)
        self.p_ready.grid(row=1, column=0, padx=16, pady=(0, 14), sticky="w")
        if self.cfg.data.get("notify_ready", True):
            self.p_ready.select()

        if IS_WIN or IS_MAC:  # on Linux the print plug-in logs to CUPS, so there is no file to turn on
            self.p_debug = ctk.CTkSwitch(ask, text="Save a debug log (for troubleshooting)", command=self.save_debug_log)
            self.p_debug.grid(row=1, column=1, padx=16, pady=(0, 14), sticky="w")
            if self.cfg.data.get("debug_log"):
                self.p_debug.select()

    def save_debug_log(self):
        cfg = cl.ClientConfig()     # fresh copy: the tray helper may have changed other settings
        cfg.data["debug_log"] = self.cfg.data["debug_log"] = bool(self.p_debug.get())
        cfg.save()

    def save_notify(self):
        cfg = cl.ClientConfig()
        cfg.data["notify_ready"] = self.cfg.data["notify_ready"] = bool(self.p_ready.get())
        cfg.save()

    def load_prefs_ui(self):
        """(Re)fill the Printing page from the saved defaults."""
        self._loading_prefs = True
        servers = [s.name for s in self.cfg.servers()]
        self.p_server.configure(values=servers or ["-"])
        pr = self.cfg.prefs()
        cur = pr["server"] if pr["server"] in servers else (self.cfg.data.get("default") if servers else "-")
        self.p_server.set(cur if cur in servers else (servers[0] if servers else "-"))
        self.p_opts.load(pr)
        (self.p_ask.deselect if self.cfg.data.get("agent_auto", True) else self.p_ask.select)()
        self._loading_prefs = False
        self._load_printers_for(self.p_server.get())

    def on_pref_server(self, name):
        self._load_printers_for(name)
        self.save_prefs()

    def _load_printers_for(self, name):
        servers = {s.name: s for s in self.cfg.servers()}
        if name not in servers:
            self.p_printer.configure(values=["Server default"])
            self.p_printer.set("Server default")
            return

        def work():
            try:
                names, default = cl.list_printers(servers[name])
                self.q.put(("pprinters", name, names, default))
            except cl.ClientError as e:
                self.q.put(("toast", f"✘ {e}"))
        threading.Thread(target=work, daemon=True).start()

    def save_prefs(self):
        if self._loading_prefs:
            return
        try:
            vals = self.p_opts.values()
        except cl.ClientError as e:
            self.toast(str(e))
            return
        printer = self.p_printer.get()
        self.cfg.set_prefs(server=self.p_server.get() if self.p_server.get() != "-" else "",
                           printer="" if printer == "Server default" else printer, **vals)
        self.cfg.data["agent_auto"] = not bool(self.p_ask.get())
        self.cfg.save()
        self._refresh_status()

    # ---------------------------------------------------------------- waiting page
    def _build_waiting(self, p):
        self._title(p, "Waiting", "Jobs not finished yet: waiting for you to turn the paper over, or kept here "
                                  "while the server is off.")
        p.grid_rowconfigure(2, weight=1)
        self.wait_box = Scroll(p)
        self.wait_box.grid(row=2, column=0, sticky="nsew", padx=(18, 24))
        self.wait_box.grid_columnconfigure(0, weight=1)

    def load_waiting(self):
        servers = self.cfg.servers()

        def work():
            found = []
            for s in servers:
                try:
                    found += [(s, j) for j in cl.waiting_jobs(s)]
                except cl.ClientError:
                    pass        # off, or older than 1.4.7
            self.q.put(("waiting", found))
        threading.Thread(target=work, daemon=True).start()
        self.render_waiting()

    def render_waiting(self):
        kept = sending.outbox()
        stamp = repr((kept, self._waiting))
        if stamp == getattr(self, "_wait_stamp", None):
            return
        self._wait_stamp = stamp
        for w in self.wait_box.winfo_children():
            w.destroy()
        # name, the line under it, that line with its names whole, continue, cancel
        rows = [(j["file"], j["error"] or f"Not sent yet: waiting for {clip(j['server'])}",
                 j["error"] or f"Not sent yet: waiting for {j['server']}", None,
                 lambda i=j["id"]: self._cancel_kept(i)) for j in kept]
        for s, j in self._waiting:
            if j["stage"] == "flip":
                text = whole = j.get("instructions", "")
                go = lambda s=s, j=j: self._work(lambda: sending.flip_continue(s, j["id"]), "Back side sent ✔")
            else:
                # on the old shared token this can be the phone's job, so don't just say cancel
                held = "Held on {} for {}. Scan the printer's QR with the phone that sent it, or cancel it."
                text = held.format(clip(s.name), clip(j["printer"]))
                whole = held.format(s.name, j["printer"])
                go = None
            rows.append((j["file"], text, whole, go,
                         lambda s=s, j=j: self._work(lambda: cl.cancel(s, j["id"]), "Cancelled ✔")))
        if not rows:
            ctk.CTkLabel(self.wait_box, text="Nothing is waiting.", text_color=GREY).grid(pady=16, sticky="w")
        for i, (name, text, whole, go, drop) in enumerate(rows):
            card = ctk.CTkFrame(self.wait_box)
            card.grid(row=i, column=0, sticky="ew", pady=5)
            card.grid_columnconfigure(0, weight=1)
            shown = short(name, 370, 15, True)
            label = ctk.CTkLabel(card, text=shown, font=f(15, True), anchor="w")
            label.grid(row=0, column=0, sticky="w", padx=16, pady=(10, 0))
            tip_if_cut(label, name, shown)
            under = ctk.CTkLabel(card, text=text, text_color=GREY, anchor="w", justify="left", wraplength=380)
            under.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 10))
            if whole != text:
                tip(under, whole)
            if go:
                ctk.CTkButton(card, text="Continue", width=90, command=go).grid(row=0, column=1, rowspan=2, padx=4)
            ctk.CTkButton(card, text="Cancel", width=76, **WARN, command=drop).grid(
                row=0, column=2, rowspan=2, padx=(4, 16))

    def _cancel_kept(self, job_id):
        sending.drop(job_id)
        self.render_waiting()

    def _work(self, action, done):
        """Runs a request to a server, then refreshes the list."""
        def work():
            try:
                reply = action()
                self.q.put(("toast", (reply or {}).get("warning") or done))
            except cl.ClientError as e:
                self.q.put(("toast", f"✘ {e}"))
            self.q.put(("reload_waiting",))
        self.toast("Working…")
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- Windows: virtual printer page
    def _build_vprinter(self, p):
        self._title(p, "Virtual printer", "Adds a printer called “TailPrint Time” to Windows. Print to it from Word, "
                                          "Chrome, Photos… and the job goes to your server. A small helper in the "
                                          "system tray catches the jobs, so keep it running.")
        card = ctk.CTkFrame(p)
        card.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        self.vp_status = ctk.CTkLabel(card, text="Checking…", anchor="w", font=f(16, True))
        self.vp_status.grid(row=0, column=0, sticky="w", padx=16, pady=16)
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.grid(row=3, column=0, sticky="w", padx=20, pady=8)
        for text, cmd, color in (("Install / repair printer…", self._vp_install, None),
                                 ("Send a test page", self._vp_test, "gray40"),
                                 ("Start helper", self._vp_start_agent, "gray40"),
                                 ("Remove printer…", self._vp_remove, "gray40")):
            kw = QUIET if color else {}
            ctk.CTkButton(row, text=text, command=cmd, **kw).pack(side="left", padx=4)
        ctk.CTkLabel(p, anchor="w", text_color=GREY, wraplength=620, justify="left",
                     text="Installing needs administrator approval (a Windows prompt appears). "
                          "Print problems? See the Activity page. For more detail turn on the debug log on the "
                          "Printing page; it writes %APPDATA%\\TailPrint\\agent.log."
                     ).grid(row=4, column=0, sticky="w", padx=26, pady=4)
        self._vp_refresh()

    def _vp_refresh(self):
        from . import printer_win

        def work():
            st = printer_win.status()
            text = {"installed": "✔ The “TailPrint Time” printer is installed",
                    "missing": "✘ Not installed yet. Click “Install / repair printer…”"}.get(st, "Couldn't check the printer")
            self.q.put(("vp_status", text, st))
        threading.Thread(target=work, daemon=True).start()

    def _vp_install(self):
        from . import printer_win
        self.toast("Waiting for administrator approval…" if printer_win.install() else "Install was cancelled")
        self.after(7000, self._vp_refresh)

    def _vp_remove(self):
        from . import printer_win
        printer_win.remove()
        self.after(7000, self._vp_refresh)

    def _vp_test(self):
        from . import printer_win

        def work():
            try:
                printer_win.send_test_page()
                self.q.put(("toast", "Test page sent. It should reach your printer in a moment."))
            except Exception as e:
                self.q.put(("toast", f"✘ Test failed: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _vp_start_agent(self):
        subprocess.Popen([sys.executable, "--agent"] if getattr(sys, "frozen", False)
                         else [sys.executable, "-m", "tailprint.client_gui_main", "--agent"], close_fds=True)
        self.toast("Helper started (look for the printer icon in the system tray).")

    # ---------------------------------------------------------------- macOS: Print dialog entry
    def _build_print_menu(self, p):
        self._title(p, "Print menu", "In any Mac app choose File → Print, open the PDF menu at the bottom and pick "
                                     "“Send to TailPrint Time”. The job uses the settings on the Printing page.")
        card = ctk.CTkFrame(p)
        card.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        self.pm_status = ctk.CTkLabel(card, text="", anchor="w", font=f(16, True))
        self.pm_status.grid(row=0, column=0, sticky="w", padx=16, pady=16)
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.grid(row=3, column=0, sticky="w", padx=20, pady=8)
        ctk.CTkButton(row, text="Add to Print menu", command=lambda: self._print_menu(True)).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Remove", **QUIET,
                      command=lambda: self._print_menu(False)).pack(side="left", padx=4)
        self.after(100, self._print_menu_refresh)

    def _print_menu(self, add):
        from . import mac_print
        try:
            mac_print.install() if add else mac_print.remove()
        except OSError as e:
            self.toast(f"✘ {e}")
        self._print_menu_refresh()

    def _print_menu_refresh(self):
        from . import mac_print
        on = mac_print.installed()
        marks.put(self.pm_status, "✔ “Send to TailPrint Time” is in the Print menu" if on else "✘ Not added yet")
        marks.put(self.sys_lbl, "✔ Added" if on else "Not added yet", size=22)

    # ---------------------------------------------------------------- Linux: system printers page
    def _build_system(self, p):
        self._title(p, "System printers", "Make your server's printers show up in every Linux app's Print dialog "
                                          "(LibreOffice, Firefox, GNOME/KDE apps…). One printer per server printer.")
        card = ctk.CTkFrame(p)
        card.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        card.grid_columnconfigure(0, weight=1)
        self.sys_list = ctk.CTkLabel(card, text="Checking…", anchor="w", justify="left", wraplength=600)
        self.sys_list.grid(row=0, column=0, sticky="w", padx=16, pady=16)
        cmds = ctk.CTkFrame(p)
        cmds.grid(row=3, column=0, sticky="ew", padx=24, pady=6)
        cmds.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(cmds, text="Run in a terminal (asks for your password once):", text_color=GREY, anchor="w").grid(
            row=0, column=0, sticky="w", padx=16, pady=(14, 2))
        for i, c in enumerate(("tailprint-time cups add", "tailprint-time cups remove")):
            e = ctk.CTkEntry(cmds)
            e.insert(0, c)
            e.configure(state="readonly")
            e.grid(row=i + 1, column=0, sticky="ew", padx=(16, 8), pady=4)
            ctk.CTkButton(cmds, text="Copy", width=70,
                          command=lambda t=c: (self.clipboard_clear(), self.clipboard_append(t), self.toast("Copied ✔"))
                          ).grid(row=i + 1, column=1, padx=(0, 16))
        ctk.CTkFrame(cmds, height=8, fg_color="transparent").grid(row=3, column=0)
        self._refresh_system_queues()

    def _refresh_system_queues(self):
        def work():
            try:
                from . import cups_setup
                qs = cups_setup.queues_for()
            except Exception:
                qs = []
            self.q.put(("sys_queues", qs))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- activity page
    def _build_activity(self, p):
        self._title(p, "Activity")
        p.grid_rowconfigure(2, weight=1)
        self.log_box = ctk.CTkTextbox(p, font=ctk.CTkFont(family="Consolas" if IS_WIN else "Menlo" if IS_MAC else "DejaVu Sans Mono", size=13),
                                      wrap="word", activate_scrollbars=False)
        self.log_box.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 16))
        self.log_box.configure(state="disabled")
        self.log_box.bind("<Button-1>", lambda e: self.log_box.focus_set())  # so the arrow keys scroll it
        ctk.CTkButton(p, text="Open data folder", width=140, **QUIET,
                      command=lambda: open_path(str(__import__("tailprint.paths", fromlist=["data_dir"]).data_dir()))
                      ).grid(row=3, column=0, sticky="w", padx=24, pady=(0, 14))

    def render_activity(self):
        self._act_stamp = self.activity.stamp()
        rows = []
        for i in self.activity.recent():
            symbol, words = i["text"][:1], i["text"]
            if symbol in marks.SYMBOLS:    # a warning or a wait says more than ok / not ok
                words = words[1:].strip()
            else:
                symbol = "✔" if i["ok"] else "✘"
            rows.append((symbol, f"{i['t']}  {words}"))
        marks.fill(self.log_box, rows, "Nothing yet. Print something to the TailPrint Time printer!")

    # ---------------------------------------------------------------- main loop
    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "toast":
                    self.toast(msg[1])
                elif kind == "events":
                    self._ticking = False
                    for title, message, _ok in msg[1]:
                        self.toast(f"{title}: {message}", 15000)
                        if not IS_WIN:
                            notify(title, message)
                    if msg[1] and self.current == "waiting":
                        self.load_waiting()
                elif kind == "waiting":
                    self._waiting = msg[1]
                    self.render_waiting()
                elif kind == "reload_waiting":
                    self.load_waiting()
                elif kind == "changed":
                    self.check_servers()
                elif kind == "health":
                    self.health = msg[1]
                    self.render_servers()
                elif kind == "added":
                    _, server, names, default = msg
                    first = not self.cfg.servers()
                    self.cfg.add(server)
                    self.link_entry.delete(0, "end")
                    for e in (self.m_name, self.m_url, self.m_token):
                        e.delete(0, "end")
                    self.health[server.name] = (True, f"{len(names)} printer(s)", names, default)
                    self.render_servers()
                    self.load_prefs_ui()
                    self.toast(f"✔ Added {clip(server.name)} ({len(names)} printer(s))")
                    if first:
                        self.show("printing")
                elif kind == "pprinters":
                    _, sname, names, default = msg
                    if sname == self.p_server.get():
                        self.p_printer.configure(values=["Server default"] + names)
                        want = self.cfg.prefs()["printer"]
                        self.p_printer.set(want if want in names else "Server default")
                elif kind == "vp_status":
                    marks.put(self.vp_status, msg[1])
                    marks.put(self.sys_lbl, "✔ Installed" if msg[2] == "installed" else "Not installed yet",
                              size=22)
                elif kind == "sys_queues":
                    qs = msg[1]
                    text = ("Added to Linux apps:\n" + "\n".join(f"  • {clip(q)}" for q, _ in qs)) if qs else \
                        "None added yet. Run the first command below."
                    self.sys_list.configure(text=text)
                    marks.put(self.sys_lbl, f"{len(qs)} printer(s) added" if qs else "None added yet", size=22)
        except queue.Empty:
            pass
        self._refresh_status()
        if self.activity.stamp() != self._act_stamp and self.pages["activity"].winfo_ismapped():
            self.render_activity()
        self.after(300, self.poll)


# ====================================================================== small "ask me" dialog
class JobDialog(ctk.CTk):
    """Shown for files opened with / sent to TailPrint Time (and for virtual-printer jobs when 'ask first' is on)."""

    def __init__(self, files, delete_after=False):
        super().__init__()
        guigc.guard(self)
        self.files, self.delete_after = [str(x) for x in files], delete_after
        self.flips = []           # two-sided by hand: (server, job) still to be turned over
        self.cfg = cl.ClientConfig()
        self.activity = ActivityLog()
        self.q = queue.Queue()
        self.busy = False
        self.title("TailPrint Time · Print")
        fixed_window(self, 580, 620)
        self.after(250, lambda: _set_window_icon(self))
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)     # keeps the buttons at the bottom

        logo = Image.open(asset("tray.png"))
        self._logo = ctk.CTkImage(light_image=logo, dark_image=logo, size=(56, 56))
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 4))
        ctk.CTkLabel(head, text="", image=self._logo).pack(side="left", padx=(0, 12))
        names = [Path(x).name for x in self.files]
        more = f" and {len(names) - 2} more" if len(names) > 2 else ""
        shown = ", ".join(short(n, 360 if len(names) == 1 else 140) for n in names[:2]) + more
        box = ctk.CTkFrame(head, fg_color="transparent")
        box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(box, text="Print", font=f(22, True), anchor="w").pack(anchor="w")
        label = ctk.CTkLabel(box, text=shown if self.files else "No file", text_color=GREY, anchor="w", wraplength=380,
                             justify="left")
        label.pack(anchor="w")
        if "…" in shown or more:
            tip(label, "\n".join(names))

        where = ctk.CTkFrame(self)
        where.grid(row=1, column=0, sticky="ew", padx=20, pady=8)
        where.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(where, text="Server").grid(row=0, column=0, padx=(16, 12), pady=(14, 6), sticky="w")
        self.server_menu = NameMenu(where, values=["-"], command=self.on_server)
        self.server_menu.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=(14, 6))
        ctk.CTkLabel(where, text="Printer").grid(row=1, column=0, padx=(16, 12), pady=(6, 14), sticky="w")
        self.printer_menu = NameMenu(where, values=["-"])
        self.printer_menu.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=(6, 14))

        opts = ctk.CTkFrame(self)
        opts.grid(row=2, column=0, sticky="ew", padx=20, pady=8)
        opts.grid_columnconfigure(0, weight=1)
        self.opts = OptionsPanel(opts)
        self.opts.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 0))
        self.pages = ctk.CTkEntry(opts, placeholder_text="Pages: all (e.g. 1-3,5)")
        self.pages.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 14))

        self.status = ctk.CTkLabel(self, text="", text_color=GREY, anchor="w", wraplength=480, justify="left")
        self.status.grid(row=3, column=0, sticky="ew", padx=24, pady=(4, 0))
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=4, column=0, sticky="ew", padx=20, pady=14)
        btns.grid_columnconfigure(1, weight=1)
        ctk.CTkButton(btns, text="Cancel", width=100, **QUIET,
                      command=self.destroy).grid(row=0, column=0)
        self.print_btn = GoButton(btns, "Print", self._go, width=420)
        self.print_btn.grid(row=0, column=1, sticky="e", padx=(12, 0))

        pr = self.cfg.prefs()
        self.opts.load(pr)
        servers = [s.name for s in self.cfg.servers()]
        self.server_menu.configure(values=servers or ["(no servers: open TailPrint Time Client)"])
        want = pr["server"] if pr["server"] in servers else (self.cfg.data.get("default") or (servers[0] if servers else ""))
        self.server_menu.set(want if want in servers else (servers[0] if servers else "(no servers: open TailPrint Time Client)"))
        self.on_server(self.server_menu.get())
        self.after(200, self.poll)
        if IS_MAC:
            self.after(400, self._to_front)

    def _to_front(self):
        """A second copy of the app opens behind the one already on screen: bring this pop-up forward."""
        from AppKit import NSApplication
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.attributes("-topmost", True)
        self.lift()
        self.focus_force()

    def _server(self):
        try:
            return self.cfg.find(self.server_menu.get())
        except cl.ClientError:
            return None

    def on_server(self, _name):
        s = self._server()
        if not s:
            return
        marks.put(self.status, f"Connecting to {clip(s.name)}…")

        def work():
            try:
                names, default = cl.list_printers(s)
                self.q.put(("printers", s.name, names, default))
            except cl.ClientError as e:
                self.q.put(("status", f"✘ {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _go(self):
        """The big button: print, or (two-sided by hand) print the other side."""
        self.do_continue() if self.flips else self.do_print()

    def do_print(self):
        if self.busy:
            return
        s = self._server()
        if not s:
            marks.put(self.status, "Add a server first (open TailPrint Time Client).")
            return
        try:
            opts = self.opts.values()
        except cl.ClientError as e:
            marks.put(self.status, str(e))
            return
        opts.update(printer=self.printer_menu.get() if self.printer_menu.get() != "-" else "",
                    pages=self.pages.get().strip())
        self.busy = True
        self.print_btn.enable(False)
        files = list(self.files)

        def work():
            warning, notes, flips, saved = "", {}, [], 0
            for i, fp in enumerate(files, 1):
                self.q.put(("status", f"Sending {i}/{len(files)}: {clip(Path(fp).name)}…"))
                try:
                    job = opts
                    if self.delete_after and not opts["paper"]:  # from the virtual printer: its page size
                        job = {**opts, "paper": papers.from_pdf(fp)}
                    reply = sending.send(s, fp, **job)
                    saved += reply.get("sheets_saved", 0)
                except cl.ClientError as e:
                    self.activity.add(f"✘ {Path(fp).name}: {e}", ok=False)
                    self.q.put(("done", False, f"✘ {clip(Path(fp).name)}: {e}"))
                    return
                if reply["status"] == "flip":
                    flips.append((s, reply))
                elif reply["status"] == "waiting":
                    notes["waiting"] = reply["warning"]
                else:
                    warning = reply.get("warning") or warning
            if flips:
                self.q.put(("flip", flips, warning))
                return
            if warning:
                self.activity.add("⚠ " + warning, ok=False)
                self.q.put(("done", True, "⚠ " + warning))
                return
            if notes:
                text = " ".join(notes.values())
                self.activity.add("⏳ " + text)
                self.q.put(("done", True, "⏳ " + text))
                return
            self.activity.add(f"✔ Sent {len(files)} file(s) to {opts['printer'] or 'the default printer'} on {s.name}")
            self.q.put(("done", True, f"✔ Sent · {cl.saved_text(saved)}" if saved else "✔ Sent"))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "status":
                    marks.put(self.status, msg[1])
                elif msg[0] == "printers":
                    _, sname, names, default = msg
                    if sname == self.server_menu.get():
                        self.printer_menu.configure(values=names or ["-"])
                        want = self.cfg.prefs()["printer"]
                        self.printer_menu.set(want if want in names else (default or (names[0] if names else "-")))
                        marks.put(self.status, "" if names else f"{clip(sname)} has no printers enabled")
                elif msg[0] == "turned":
                    self.busy = False
                    self.print_btn.enable(True)
                    if not msg[1]:
                        marks.put(self.status, f"✘ {msg[2]}")
                    else:
                        self.flips.pop(0)
                        if self.flips:
                            self._ask_turn(msg[2])
                        elif msg[2]:
                            marks.put(self.status, f"⚠ {msg[2]}")
                            self.print_btn.enable(False)
                        else:
                            self.destroy()
                            return
                elif msg[0] == "flip":
                    self.busy = False
                    self.flips = msg[1]
                    self._remove_temporary()
                    self._ask_turn(msg[2])
                elif msg[0] == "done":
                    self.busy = False
                    self.print_btn.enable(True)
                    marks.put(self.status, msg[2])
                    if msg[1]:
                        self._remove_temporary()
                        self.print_btn.enable(False)    # it went out: a second click would print it again
                        if not msg[2].startswith(("⚠", "⏳")):  # a warning stays on screen
                            self.after(2000 if "saved" in msg[2] else 700, self.destroy)
                            return
        except queue.Empty:
            pass
        self.after(200, self.poll)

    def _remove_temporary(self):
        if self.delete_after:
            for fp in self.files:
                try:
                    Path(fp).unlink()
                except OSError:
                    pass

    # ---- two-sided by hand ----
    def _ask_turn(self, warning=""):
        server, job = self.flips[0]
        first = f"⚠ {warning}\n" if warning else ""
        marks.put(self.status, f"{first}{clip(job['file'])}: {job['instructions']}")
        self.print_btn.configure(text="Continue (print the other side)")
        self.print_btn.enable(True)

    def do_continue(self):
        if self.busy or not self.flips:
            return
        self.busy = True
        self.print_btn.enable(False)
        server, job = self.flips[0]
        marks.put(self.status, "Printing the other side…")

        def work():
            try:
                reply = sending.flip_continue(server, job["id"])
                self.q.put(("turned", True, reply.get("warning", "")))
            except cl.ClientError as e:
                self.q.put(("turned", False, str(e)))
        threading.Thread(target=work, daemon=True).start()
