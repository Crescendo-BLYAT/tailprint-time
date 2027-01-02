import platform
import queue
import threading
import time
import urllib.parse
import webbrowser
from tkinter import PhotoImage, messagebox

import customtkinter as ctk
import qrcode

from . import (APP_NAME, SERVER_NAME, autostart, background, devices, firewall, logs, netutil,
               printers, printing, updates)
from . import guigc, marks
from .paths import asset, data_dir
from .about_ui import build_about
from .device_ui import build_devices
from .guest_ui import build_guests
from .qr_ui import open_qr
from .theme import GOOD, QUIET, SOFT, SUB, WARN, GoButton, Sidebar, header, hero, section
from .tray import Tray
from .update_ui import UpdateBanner, open_update
from .ui import Scroll, fixed_window, scroll_keys, short, tip, tip_if_cut
from .util import IS_MAC, IS_WIN, clip, notify, open_path

GREY = SUB
COLORS = {"running": GOOD, "starting": "#D9A400", "stopped": SUB, "error": ("#B0430C", "#FFA06B")}


def f(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


class App(ctk.CTk):
    NAV = [("status", "Status"), ("printers", "Printers"), ("devices", "Devices"), ("guests", "Guests & web"),
           ("activity", "Activity"), ("settings", "Settings"),
           ("about", "About")]

    def __init__(self, cfg, service, jobs):
        super().__init__()
        guigc.guard(self)
        self.cfg, self.service, self.jobs = cfg, service, jobs
        self.cmds = queue.Queue()
        self.ts = netutil.TailscaleInfo()
        self.lan = ""                 # this computer's address on the local network
        self._ts_busy, self._ts_checked = False, 0.0
        self._qr_link, self._qr_img = None, None
        self._jobs_version = -1
        self._printer_rows = []
        self.tray = None

        self.title(SERVER_NAME)
        fixed_window(self)
        self.after(250, self._set_icon)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ----- sidebar -----
        self.side = Sidebar(self, "Server", self.NAV, self.show)
        self.side.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.nav_btns = self.side.buttons

        # ----- pages -----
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
        self._build_printers(self.pages["printers"])
        self._build_activity(self.pages["activity"])
        self._build_settings(self.pages["settings"])
        build_guests(self, self.pages["guests"])
        build_devices(self, self.pages["devices"])
        build_about(self.pages["about"], "Server", self.check_updates)

        self.toast_lbl = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=650, text_color=GREY)
        self.toast_lbl.grid(row=1, column=1, sticky="ew", padx=24, pady=(0, 8))

        self.show("status")
        scroll_keys(self)
        self.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.tray = Tray(self.cmds.put) if IS_WIN or IS_MAC else None  # Linux: no tray (use the systemd service)
        self.tray_ok = bool(self.tray and self.tray.start())
        if IS_MAC:  # Dock icon click and Cmd-Q
            self.createcommand("::tk::mac::ReopenApplication", self.show_window)
            self.createcommand("::tk::mac::Quit", self.quit_app)
        self.load_printers()
        self.after(300, self.poll)

    # ---------------------------------------------------------------- helpers
    def _set_icon(self):
        try:
            if IS_WIN:
                self.iconbitmap(str(asset("icon.ico")))
            elif not IS_MAC:  # macOS takes the Dock icon from the app bundle
                self._icon_img = PhotoImage(file=str(asset("icon.png")))
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def show(self, key):
        self.current = key
        self.pages[key].tkraise()
        self.side.select(key)

    def toast(self, text, ms=6000):
        text = marks.put(self.toast_lbl, text)
        self.after(ms, lambda: self.toast_lbl.cget("text") == text and marks.put(self.toast_lbl, ""))

    def copy(self, text, what="Copied"):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.toast(f"{what} ✔")

    def show_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def hide_window(self):
        if self.tray_ok:
            self.withdraw()
            if self.cfg.get("notifications"):
                self.tray.notify(f"{APP_NAME} is still running", "Click the printer icon in the menu bar to quit." if IS_MAC else
                                 "Right-click the tray icon to quit.")
        else:
            self.quit_app()

    def quit_app(self):
        try:
            if self.tray:
                self.tray.stop()
            threading.Thread(target=self.service.stop, daemon=True).start()
        finally:
            self.after(400, self.destroy)

    def on_job(self, job):  # called from the server thread
        self.cmds.put(("job", job))

    # ---------------------------------------------------------------- status page
    def _host(self):
        # the Tailscale name stays usable after an outage; without one, the local address
        return self.ts.dns or self.ts.ip or self.lan or platform.node()

    def _build_status(self, p):
        p.grid_columnconfigure(0, weight=1)
        UpdateBanner(p)
        p.grid_rowconfigure(6, weight=1)     # keeps the buttons at the bottom
        head = header(p, "Status", row=1, column=0, pady=(18, 4))
        self.toggle_btn = ctk.CTkButton(head, text="Stop server", width=120, height=38, corner_radius=19,
                                        font=f(14, True), command=self.toggle_server, **WARN)
        self.toggle_btn.pack(side="right")
        self.status_lbl, self.status_sub, self.dot = hero(p, "printer", row=2, column=0, pady=(4, 8))
        self._sub_full = ""
        tip(self.status_sub, lambda: self._sub_full)

        section(p, "Connect your phone", row=3, column=0, pady=(2, 4))
        conn = ctk.CTkFrame(p)
        conn.grid(row=4, column=0, sticky="ew", padx=24)
        conn.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(conn, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(20, 8), pady=14)
        ctk.CTkLabel(left, justify="left", anchor="w", wraplength=390, text_color=GREY, font=f(13),
                     text="In the Android app tap “Scan QR to connect”, or type these. Address works from "
                          "anywhere with Tailscale, Local IP on this network. The code changes after each "
                          "new device.").pack(anchor="w", pady=(0, 6))
        self.addr_var, self.local_var, self.token_var = ctk.StringVar(), ctk.StringVar(), ctk.StringVar()
        for label, var, secret in (("Address", self.addr_var, False), ("Local IP", self.local_var, False),
                                   ("Token", self.token_var, True)):
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=label, width=64, anchor="w", text_color=GREY).pack(side="left")
            e = ctk.CTkEntry(row, textvariable=var, state="readonly", show="•" if secret else "", height=36)
            e.pack(side="left", fill="x", expand=True, padx=(0, 6))
            if secret:
                self.token_entry = e
                self._show_btn = ctk.CTkButton(row, text="Show", width=56, height=32, command=self.toggle_token,
                                               **QUIET)
                self._show_btn.pack(side="left", padx=(0, 4))
            ctk.CTkButton(row, text="Copy", width=56, height=32,
                          command=lambda v=var, l=label: self.copy_field(l, v.get())).pack(side="left")
        self.qr_lbl = ctk.CTkLabel(conn, text="")
        self.qr_lbl.grid(row=0, column=1, padx=(8, 20), pady=14)

        self.ts_hint = ctk.CTkLabel(p, text="", anchor="w", justify="left", wraplength=640,
                                    text_color=("#8A5A00", "#FFC857"))
        self.ts_hint.grid(row=5, column=0, sticky="w", padx=28, pady=(8, 0))

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.grid(row=7, column=0, sticky="w", padx=24, pady=(6, 2))
        GoButton(btns, "Print a test page", self.print_test_page).pack(side="left", padx=(0, 10))
        ctk.CTkButton(btns, text="Copy pairing link", height=42, corner_radius=21, font=f(14, True),
                      command=lambda: self.copy(self._pair_link(), "Pairing link copied"), **QUIET).pack(side="left")
        self.ts_btn = ctk.CTkButton(btns, text="Get Tailscale", width=130, height=42, corner_radius=21,
                                    command=lambda: webbrowser.open("https://tailscale.com/download/windows" if IS_WIN else "https://tailscale.com/download"))
        self.ts_btn.pack(side="left", padx=(10, 0))
        if not IS_WIN and not IS_MAC:
            ctk.CTkLabel(p, anchor="w", justify="left", wraplength=640, text_color=GREY, font=f(12),
                         text="Closing this window stops the server. To keep it running in the background, use: "
                              "sudo systemctl enable --now tailprint-time-server@$USER"
                         ).grid(row=8, column=0, sticky="w", padx=28)

    def copy_field(self, label, value):
        if value.startswith("("):       # "(no Tailscale connection)" and the like
            self.toast("There is nothing to copy yet")
        else:
            self.copy(value, f"{label} copied")

    def toggle_token(self):
        hidden = self.token_entry.cget("show") == "•"
        self.token_entry.configure(show="" if hidden else "•")
        self._show_btn.configure(text="Hide" if hidden else "Show")

    def _pair_link(self):
        return netutil.pair_link(platform.node(), self._host(), self.lan, self.cfg.get("port"),
                                 devices.pairing_token())

    def _refresh_status(self):
        st = self.service.state
        port = self.cfg.get("port")
        name = platform.node()
        shown = short(name, 180)
        self._sub_full = f"{name} is ready to print · port {port}" if st == "running" and shown != name else ""
        title, line = {"running": ("Running", f"{shown} is ready to print · port {port}"),
                       "starting": ("Starting…", f"Port {port}"),
                       "stopped": ("Stopped", "Nothing can print until you start it"),
                       "error": ("Problem", str(self.service.error))}[st]
        self.status_lbl.configure(text=title)
        self.status_sub.configure(text=line)
        self.dot.configure(text_color=COLORS[st], text="●  On" if st == "running" else "●  Off")
        busy = st in ("running", "starting")
        self.toggle_btn.configure(text="Stop server" if busy else "Start server", **(WARN if busy else SOFT))
        gateway = bool(self.cfg.get("tailscale_gateway"))
        if not self._ts_checked:
            self.addr_var.set("Checking…")
            self.local_var.set("Checking…")
        else:
            if self.ts.online:
                addr = f"{self.ts.dns or self.ts.ip}:{port}"
            elif gateway and self.lan:
                addr = f"{self.lan}:{port}"
            else:
                addr = "(no Tailscale connection)"
            self.addr_var.set(addr)
            self.local_var.set(f"{self.lan}:{port}" if self.lan else "(no local network)")
        self.token_var.set(devices.pairing_token())

        link = self._pair_link()
        if link != self._qr_link:
            self._qr_link = link
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(link)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")
            self._qr_img = ctk.CTkImage(light_image=img, dark_image=img, size=(170, 170))
            self.qr_lbl.configure(image=self._qr_img)

        if self._ts_checked and self.lan and not (self.cfg.get("allow_lan") or gateway):
            local_off = "\nLocal IP works only with “home Wi-Fi” switched on in Settings."
        else:
            local_off = ""
        if gateway and not self.ts.online:
            self.ts_btn.pack_forget()
            if self.lan:
                self.ts_hint.grid_remove()
            else:
                self.ts_hint.configure(text="No local network address found for router-based Tailscale.")
                self.ts_hint.grid()
        elif not self.ts.installed:
            self.ts_hint.configure(text="Tailscale isn't installed on this computer. Install it and sign in — or if "
                                        "Tailscale runs on your router, turn on “Tailscale is on my router” in Settings."
                                        + local_off)
            self.ts_hint.grid()
            self.ts_btn.pack(side="left", padx=(10, 0))
        elif not self.ts.running:
            self.ts_hint.configure(text="Tailscale is installed but not connected. Open it and sign in." + local_off)
            self.ts_hint.grid()
            self.ts_btn.pack_forget()
        else:
            if local_off:
                self.ts_hint.configure(text=local_off.strip())
                self.ts_hint.grid()
            else:
                self.ts_hint.grid_remove()
            self.ts_btn.pack_forget()

    def toggle_server(self):
        busy = self.service.state in ("running", "starting")
        self.toggle_btn.configure(state="disabled")
        threading.Thread(target=lambda: (self.service.stop() if busy else self.service.start()), daemon=True).start()
        self.after(1500, lambda: self.toggle_btn.configure(state="normal"))

    # ---------------------------------------------------------------- printers page
    def _build_printers(self, p):
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(2, weight=1)
        header(p, "Printers", row=0, column=0, pady=(18, 2))
        top = ctk.CTkFrame(p, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        ctk.CTkLabel(top, text=f"Any printer installed in {'Windows' if IS_WIN else 'this computer'} works: USB, Wi-Fi, network or shared.",
                     text_color=GREY).pack(side="left")
        ctk.CTkButton(top, text="Add a printer…", width=120, **QUIET,
                      command=lambda: open_path(
                          "ms-settings:printers" if IS_WIN else
                          "x-apple.systempreferences:com.apple.Print-Scan-Settings.extension" if IS_MAC else
                          "http://localhost:631/admin")).pack(side="right", padx=(6, 0))
        ctk.CTkButton(top, text="Refresh", width=80, command=self.load_printers).pack(side="right")
        self.printer_list = Scroll(p)
        self.printer_list.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 12))
        self.printer_list.grid_columnconfigure(0, weight=1)
        self.default_var = ctk.StringVar(value=self.cfg.get("default_printer"))

    def load_printers(self):
        def work():
            try:
                self.cmds.put(("printers", printers.list_printers(force=True)))
            except Exception as e:
                self.cmds.put(("toast", f"Couldn't read printers: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _render_printers(self, items):
        for w in self.printer_list.winfo_children():
            w.destroy()
        if not items:
            ctk.CTkLabel(self.printer_list, text="No printers found. Click “Add a printer…”.",
                         text_color=GREY).grid(pady=30)
            return
        default = printers.default_printer_name(self.cfg)
        self.default_var.set(default)
        for i, pr in enumerate(items):
            row = ctk.CTkFrame(self.printer_list)
            row.grid(row=i, column=0, sticky="ew", pady=4)
            row.grid_columnconfigure(0, weight=1)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.grid(row=0, column=0, sticky="w", padx=12, pady=10)
            tag = "   (virtual)" if pr.virtual else ""
            driver = pr.driver or "Unknown driver"
            shown = short(pr.name, 270 - (80 if tag else 0), 15, True)
            title = ctk.CTkLabel(info, text=shown + tag, font=f(15, True), anchor="w")
            title.pack(anchor="w")
            tip_if_cut(title, pr.name, shown)
            # the status matters most, so the driver and port give way to it
            ctk.CTkLabel(info, text=f"{short(driver + '  ·  ' + pr.port, 190)}  ·  {pr.status}",
                         text_color=GREY, anchor="w", justify="left", wraplength=270).pack(anchor="w")
            var = ctk.BooleanVar(value=self.cfg.printer_enabled(pr.name, pr.virtual))
            ctk.CTkSwitch(row, text="On phone", variable=var, width=100,
                          command=lambda n=pr.name, v=var: self.set_enabled(n, v.get())).grid(row=0, column=1, padx=8)
            ctk.CTkRadioButton(row, text="Default", variable=self.default_var, value=pr.name, width=80,
                               command=lambda n=pr.name: self.set_default(n)).grid(row=0, column=2, padx=8)
            ctk.CTkButton(row, text="Test", width=56, **QUIET,
                          command=lambda n=pr.name: self.print_test_page(n)).grid(row=0, column=3, padx=(0, 6))
            ctk.CTkButton(row, text="QR", width=44, **QUIET,
                          command=lambda n=pr.name: open_qr(self, n)).grid(row=0, column=4, padx=(0, 12))

    def set_enabled(self, name, value):
        m = dict(self.cfg.get("printer_enabled"))
        m[name] = bool(value)
        self.cfg.set(printer_enabled=m)

    def set_default(self, name):
        self.cfg.set(default_printer=name)
        self.toast(f"Default printer: {clip(name)}")

    def print_test_page(self, name=None):
        def work():
            target = name or printers.default_printer_name(self.cfg)
            if not target:
                self.cmds.put(("toast", "No printer available. Add one in the Printers tab."))
                return
            try:
                printing.print_test_page(target)
                self.cmds.put(("toast", f"Test page sent to {clip(target)} ✔"))
            except Exception as e:
                self.cmds.put(("toast", f"Test page failed: {e}"))
        self.toast("Sending test page…")
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- activity page
    def _build_activity(self, p):
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(1, weight=1)
        header(p, "Activity", row=0, column=0, pady=(18, 8))
        self.log_box = ctk.CTkTextbox(p, font=ctk.CTkFont(family="Consolas" if IS_WIN else "Menlo" if IS_MAC else "DejaVu Sans Mono", size=13), wrap="word",
                                      activate_scrollbars=False)
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 16))
        self.log_box.configure(state="disabled")
        self.log_box.bind("<Button-1>", lambda e: self.log_box.focus_set())  # so the arrow keys scroll it

    def _render_jobs(self):
        self._jobs_version = self.jobs.version
        rows = []
        for j in self.jobs.recent():
            mark = "✘" if not j.ok else "⏸" if j.kind == "held" else "⚠" if j.message else "✔"
            extra = f"  ({j.message})" if j.message else ""
            rows.append((mark, f"{j.time}  {j.file}  →  {j.printer}  ×{j.copies}{extra}"))
        marks.fill(self.log_box, rows, "Nothing printed yet. Share a file from your phone!")

    # ---------------------------------------------------------------- settings page
    def _build_settings(self, p):
        p.grid_columnconfigure(0, weight=1)
        header(p, "Settings", row=0, column=0, pady=(18, 6))
        box = ctk.CTkFrame(p)
        box.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        box.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(box, text="Port").grid(row=0, column=0, sticky="w", padx=16, pady=(16, 6))
        self.port_var = ctk.StringVar(value=str(self.cfg.get("port")))
        ctk.CTkEntry(box, textvariable=self.port_var, width=100).grid(row=0, column=1, sticky="w", pady=(16, 6))

        ctk.CTkLabel(box, text="Scaling").grid(row=1, column=0, sticky="w", padx=16, pady=6)
        self.scale_names = {"Fit to page": "fit", "Shrink large only": "shrink", "Actual size": "none"}
        cur = next(k for k, v in self.scale_names.items() if v == self.cfg.get("scale"))
        self.scale_var = ctk.StringVar(value=cur)
        ctk.CTkOptionMenu(box, values=list(self.scale_names), variable=self.scale_var,
                          width=180).grid(row=1, column=1, sticky="w", pady=6)

        self.sw = {}
        switches = [
                ("start_with_windows", f"Start TailPrint Time when I {'sign in to Windows' if IS_WIN else 'log in'}"),
                *([("start_minimized", f"Start hidden in the {'menu bar' if IS_MAC else 'system tray'}")]
                  if IS_WIN or IS_MAC else []),
                ("notifications", "Show a notification when something prints"),
                ("allow_lan", "Also allow devices on my home Wi-Fi (not just Tailscale)"),
                ("tailscale_gateway", "Tailscale is on my router (subnet router — not installed on this PC)"),
                ("keep_awake", "Keep this computer awake while the server is running"),
                ("debug_log", "Save a debug log (for troubleshooting)")]
        for i, (key, label) in enumerate(switches):
            var = ctk.BooleanVar(value=bool(self.cfg.get(key)))
            self.sw[key] = var
            ctk.CTkSwitch(box, text=label, variable=var).grid(row=2 + i, column=0, columnspan=2, sticky="w",
                                                              padx=16, pady=5)
        bg_row = 2 + len(switches)
        if background.available():
            self.bg_var = ctk.BooleanVar(value=background.enabled())
            ctk.CTkSwitch(box, text="Print even before anyone signs in to Windows (needs admin approval)",
                          variable=self.bg_var, command=self.toggle_background).grid(
                row=bg_row, column=0, columnspan=2, sticky="w", padx=16, pady=5)

        btn_row = bg_row + (1 if background.available() else 0)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.grid(row=btn_row, column=0, columnspan=2, sticky="w", padx=16, pady=(10, 16))
        GoButton(row, "Save", self.save_settings, width=100, height=36).pack(side="left", padx=(0, 8))
        if IS_WIN:
            ctk.CTkButton(row, text="Fix firewall", width=110, **QUIET,
                          command=self.fix_firewall).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="Open data folder", width=130, **QUIET,
                      command=lambda: open_path(str(data_dir()))).pack(side="left")

        ctk.CTkLabel(p, anchor="w", justify="left", wraplength=640, text_color=GREY,
                     text="Duplex, black & white and paper size are sent from the phone and applied only if your "
                          "printer supports them. Word/Excel/PowerPoint files need "
                          + ("LibreOffice or Microsoft Office installed on this PC." if IS_WIN
                             else "LibreOffice installed on this computer.")).grid(row=2, column=0, sticky="w", padx=26, pady=10)

    def save_settings(self):
        try:
            port = int(self.port_var.get())
            assert 1024 <= port <= 65535
        except Exception:
            messagebox.showerror(APP_NAME, "Port must be a number between 1024 and 65535.")
            return
        old = (self.cfg.get("port"), self.cfg.get("allow_lan"), self.cfg.get("tailscale_gateway"))
        old_awake = self.cfg.get("keep_awake")
        self.cfg.set(port=port, scale=self.scale_names[self.scale_var.get()],
                     **{k: bool(v.get()) for k, v in self.sw.items()})
        logs.apply(self.cfg.get("debug_log"), "tailprint.log")
        try:
            autostart.apply(self.cfg.get("start_with_windows"))
        except Exception as e:
            self.toast(f"Couldn't change startup setting: {e}")
        network_changed = old != (port, self.cfg.get("allow_lan"), self.cfg.get("tailscale_gateway"))
        if network_changed or old_awake != self.cfg.get("keep_awake"):
            threading.Thread(target=self.service.restart, daemon=True).start()
        if network_changed:
            if IS_WIN and messagebox.askyesno(APP_NAME, "The port or network setting changed. "
                                                "Update the Windows Firewall rule now? (needs admin approval)"):
                self.fix_firewall()
        self.toast("Settings saved ✔")

    def toggle_background(self):
        on = bool(self.bg_var.get())
        if not background.set_enabled(on):
            self.bg_var.set(not on)
            self.toast("Windows didn't allow the change")
            return
        if on and not self.cfg.get("tailscale_gateway"):
            messagebox.showinfo(APP_NAME, "After approving, also turn on “Run unattended” in Tailscale "
                                          "(tray icon → Preferences), or Tailscale stays off until you sign in.")
        self.after(8000, lambda: self.bg_var.set(background.enabled()))  # show what really happened

    def fix_firewall(self):
        if not IS_WIN:
            return
        ok = firewall.allow(self.cfg.get("port"), bool(self.cfg.get("allow_lan") or self.cfg.get("tailscale_gateway")))
        self.toast("Firewall rule updated ✔" if ok else "Couldn't update the firewall rule")

    def check_updates(self):
        """Ask GitHub now, not at the next daily check."""
        if IS_WIN:
            open_update(self)     # says what is new, or that this is the newest, and installs it
            return
        self.toast("Checking for updates…")

        def work():
            try:
                found = updates.missed()
            except Exception:
                self.cmds.put(("toast", "Couldn't reach GitHub. Check the internet connection."))
                return
            if found:
                self.cmds.put(("toast", f"Version {found[0].version} is out"))
                webbrowser.open(updates.PAGE)
            else:
                self.cmds.put(("toast", "You have the newest version."))
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- main loop
    def handle(self, cmd):
        kind = cmd[0]
        if kind == "show":
            self.show_window()
        elif kind == "quit":
            self.quit_app()
        elif kind == "printers":
            self._render_printers(cmd[1])
        elif kind == "toast":
            self.toast(cmd[1])
        elif kind == "ts":
            (self.ts, self.lan), self._ts_busy, self._ts_checked = cmd[1], False, time.time()
        elif kind == "testpage":
            self.print_test_page()
        elif kind == "job":
            job = cmd[1]
            if self.cfg.get("notifications"):
                title, text = (("Held for pickup", f"{job.file} waits for its sender at {job.printer}")
                               if job.kind == "held"
                               else ("Check the printer", f"{job.file}: {job.message}") if job.ok and job.message
                               else ("Printed", f"{job.file} → {job.printer}") if job.ok
                               else ("Print failed", f"{job.file}: {job.message}"))
                if self.tray_ok:
                    self.tray.notify(title, text)
                else:
                    notify(title, text)

    def poll(self):
        try:
            while True:
                self.handle(self.cmds.get_nowait())
        except queue.Empty:
            pass
        self._refresh_status()
        if self.jobs.version != self._jobs_version:
            self._render_jobs()
        if not self._ts_busy and time.time() - self._ts_checked > 6:
            self._ts_busy = True
            threading.Thread(target=lambda: self.cmds.put(("ts", (netutil.tailscale_info(), netutil.lan_ip()))), daemon=True).start()
        self.after(500, self.poll)
