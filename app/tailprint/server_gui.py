import platform
import queue
import threading
import time
import urllib.parse
import webbrowser
from tkinter import PhotoImage, messagebox

import customtkinter as ctk
import qrcode
from PIL import Image

from . import (APP_NAME, SERVER_NAME, __version__, autostart, background, devices, firewall, logs, netutil,
               printers, printing)
from .paths import asset, data_dir
from .about_ui import build_about
from .device_ui import build_devices
from .guest_ui import build_guests
from .qr_ui import open_qr
from .tray import Tray
from .ui import Scroll, fixed_window, scroll_keys
from .util import IS_MAC, IS_WIN, notify, open_path

GREY = ("gray35", "gray65")
COLORS = {"running": "#2fa84f", "starting": "#d9a400", "stopped": "#8a8a8a", "error": "#d64545"}


def f(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


class App(ctk.CTk):
    NAV = [("status", "Status"), ("printers", "Printers"), ("devices", "Devices"), ("guests", "Guests & web"),
           ("activity", "Activity"), ("settings", "Settings"),
           ("about", "About ☕")]

    def __init__(self, cfg, service, jobs):
        super().__init__()
        self.cfg, self.service, self.jobs = cfg, service, jobs
        self.cmds = queue.Queue()
        self.ts = netutil.TailscaleInfo()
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
        side = ctk.CTkFrame(self, width=210, corner_radius=0)
        side.grid(row=0, column=0, rowspan=2, sticky="nsew")
        side.grid_propagate(False)
        logo = Image.open(asset("logo.png"))
        self._logo = ctk.CTkImage(light_image=logo, dark_image=logo, size=(150, 150))
        ctk.CTkLabel(side, text="", image=self._logo).pack(padx=18, pady=(20, 4))
        ctk.CTkLabel(side, text=APP_NAME, font=f(18, True)).pack(padx=18, pady=(0, 0))
        ctk.CTkLabel(side, text="Server", text_color=GREY).pack(padx=18, pady=(0, 14))
        self.nav_btns = {}
        for key, label in self.NAV:
            b = ctk.CTkButton(side, text=label, anchor="w", height=38, fg_color="transparent",
                              text_color=("gray10", "gray90"), hover_color=("gray80", "gray25"),
                              command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=10, pady=2)
            self.nav_btns[key] = b
        ctk.CTkLabel(side, text=f"v{__version__}", text_color=GREY).pack(side="bottom", pady=12)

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
        build_about(self.pages["about"], "Server")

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
        for k, b in self.nav_btns.items():
            b.configure(fg_color=("gray80", "gray25") if k == key else "transparent")

    def toast(self, text, ms=6000):
        self.toast_lbl.configure(text=text)
        self.after(ms, lambda: self.toast_lbl.cget("text") == text and self.toast_lbl.configure(text=""))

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
        return self.ts.dns or self.ts.ip or platform.node()

    def _build_status(self, p):
        p.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(p, text="Status", font=f(26, True)).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 8))

        card = ctk.CTkFrame(p)
        card.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
        card.grid_columnconfigure(1, weight=1)
        self.dot = ctk.CTkLabel(card, text="●", font=f(24))
        self.dot.grid(row=0, column=0, padx=(16, 8), pady=14)
        self.status_lbl = ctk.CTkLabel(card, text="", font=f(16, True), anchor="w")
        self.status_lbl.grid(row=0, column=1, sticky="w")
        self.toggle_btn = ctk.CTkButton(card, text="Stop", width=90, command=self.toggle_server)
        self.toggle_btn.grid(row=0, column=2, padx=16)

        conn = ctk.CTkFrame(p)
        conn.grid(row=2, column=0, sticky="ew", padx=24, pady=6)
        conn.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(conn, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        ctk.CTkLabel(left, text="Connect your phone", font=f(17, True)).pack(anchor="w")
        ctk.CTkLabel(left, justify="left", anchor="w", wraplength=400, text_color=GREY,
                     text="In the TailPrint Time Android app tap “Scan QR from computer”, or type the address "
                          "and token below. Your phone needs Tailscale turned on. Each device gets its own token, "
                          "so the code changes once one has connected.").pack(anchor="w", pady=(4, 12))
        self.addr_var, self.token_var = ctk.StringVar(), ctk.StringVar()
        for label, var, secret in (("Address", self.addr_var, False), ("Token", self.token_var, True)):
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=label, width=64, anchor="w").pack(side="left")
            e = ctk.CTkEntry(row, textvariable=var, state="readonly", show="•" if secret else "")
            e.pack(side="left", fill="x", expand=True, padx=6)
            if secret:
                self.token_entry = e
                ctk.CTkButton(row, text="Show", width=56, fg_color="gray40", hover_color="gray30",
                              command=self.toggle_token).pack(side="left", padx=(0, 4))
                self._show_btn = row.winfo_children()[-1]
            ctk.CTkButton(row, text="Copy", width=56, command=lambda v=var, l=label: self.copy(v.get(), f"{l} copied")
                          ).pack(side="left")
        self.qr_lbl = ctk.CTkLabel(conn, text="")
        self.qr_lbl.grid(row=0, column=1, padx=16, pady=16)

        self.ts_hint = ctk.CTkLabel(p, text="", anchor="w", justify="left", wraplength=640, text_color="#d9a400")
        self.ts_hint.grid(row=3, column=0, sticky="w", padx=26, pady=(8, 0))
        self.ts_btn = ctk.CTkButton(p, text="Get Tailscale", width=130,
                                    command=lambda: webbrowser.open("https://tailscale.com/download/windows" if IS_WIN else "https://tailscale.com/download"))
        self.ts_btn.grid(row=4, column=0, sticky="w", padx=24, pady=6)

        btns = ctk.CTkFrame(p, fg_color="transparent")
        btns.grid(row=5, column=0, sticky="w", padx=24, pady=10)
        ctk.CTkButton(btns, text="Print a test page", command=self.print_test_page).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Copy pairing link", fg_color="gray40", hover_color="gray30",
                      command=lambda: self.copy(self._pair_link(), "Pairing link copied")).pack(side="left")
        if not IS_WIN and not IS_MAC:
            ctk.CTkLabel(p, anchor="w", justify="left", wraplength=640, text_color=GREY,
                         text="Closing this window stops the server. To keep it running in the background, use: "
                              "sudo systemctl enable --now tailprint-time-server@$USER"
                         ).grid(row=6, column=0, sticky="w", padx=26, pady=(4, 0))

    def toggle_token(self):
        hidden = self.token_entry.cget("show") == "•"
        self.token_entry.configure(show="" if hidden else "•")
        self._show_btn.configure(text="Hide" if hidden else "Show")

    def _pair_link(self):
        q = urllib.parse.urlencode({"name": platform.node(), "url": f"{self._host()}:{self.cfg.get('port')}",
                                    "token": devices.pairing_token()})
        return f"tailprint://pair?{q}"

    def _refresh_status(self):
        st = self.service.state
        port = self.cfg.get("port")
        text = {"running": f"Running · port {port}", "starting": "Starting…", "stopped": "Stopped",
                "error": f"Problem: {self.service.error}"}[st]
        self.dot.configure(text_color=COLORS[st])
        self.status_lbl.configure(text=text)
        self.toggle_btn.configure(text="Stop" if st in ("running", "starting") else "Start")
        self.addr_var.set(f"{self._host()}:{port}")
        self.token_var.set(devices.pairing_token())

        link = self._pair_link()
        if link != self._qr_link:
            self._qr_link = link
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(link)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")
            self._qr_img = ctk.CTkImage(light_image=img, dark_image=img, size=(190, 190))
            self.qr_lbl.configure(image=self._qr_img)

        if not self.ts.installed:
            self.ts_hint.configure(text="Tailscale isn't installed on this computer. Install it and sign in, "
                                        "then use the same account on your phone.")
            self.ts_hint.grid()
            self.ts_btn.grid()
        elif not self.ts.running:
            self.ts_hint.configure(text="Tailscale is installed but not connected. Open it and sign in.")
            self.ts_hint.grid()
            self.ts_btn.grid_remove()
        else:
            self.ts_hint.grid_remove()
            self.ts_btn.grid_remove()

    def toggle_server(self):
        busy = self.service.state in ("running", "starting")
        self.toggle_btn.configure(state="disabled")
        threading.Thread(target=lambda: (self.service.stop() if busy else self.service.start()), daemon=True).start()
        self.after(1500, lambda: self.toggle_btn.configure(state="normal"))

    # ---------------------------------------------------------------- printers page
    def _build_printers(self, p):
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(p, text="Printers", font=f(26, True)).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 2))
        top = ctk.CTkFrame(p, fg_color="transparent")
        top.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))
        ctk.CTkLabel(top, text=f"Any printer installed in {'Windows' if IS_WIN else 'this computer'} works: USB, Wi-Fi, network or shared.",
                     text_color=GREY).pack(side="left")
        ctk.CTkButton(top, text="Add a printer…", width=120, fg_color="gray40", hover_color="gray30",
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
            title = pr.name + ("   (virtual)" if pr.virtual else "")
            ctk.CTkLabel(info, text=title, font=f(15, True), anchor="w", justify="left",
                         wraplength=270).pack(anchor="w")
            ctk.CTkLabel(info, text=f"{pr.driver or 'Unknown driver'}  ·  {pr.port}  ·  {pr.status}",
                         text_color=GREY, anchor="w", justify="left", wraplength=270).pack(anchor="w")
            var = ctk.BooleanVar(value=self.cfg.printer_enabled(pr.name, pr.virtual))
            ctk.CTkSwitch(row, text="On phone", variable=var, width=100,
                          command=lambda n=pr.name, v=var: self.set_enabled(n, v.get())).grid(row=0, column=1, padx=8)
            ctk.CTkRadioButton(row, text="Default", variable=self.default_var, value=pr.name, width=80,
                               command=lambda n=pr.name: self.set_default(n)).grid(row=0, column=2, padx=8)
            ctk.CTkButton(row, text="Test", width=56, fg_color="gray40", hover_color="gray30",
                          command=lambda n=pr.name: self.print_test_page(n)).grid(row=0, column=3, padx=(0, 6))
            ctk.CTkButton(row, text="QR", width=44, fg_color="gray40", hover_color="gray30",
                          command=lambda n=pr.name: open_qr(self, n)).grid(row=0, column=4, padx=(0, 12))

    def set_enabled(self, name, value):
        m = dict(self.cfg.get("printer_enabled"))
        m[name] = bool(value)
        self.cfg.set(printer_enabled=m)

    def set_default(self, name):
        self.cfg.set(default_printer=name)
        self.toast(f"Default printer: {name}")

    def print_test_page(self, name=None):
        def work():
            target = name or printers.default_printer_name(self.cfg)
            if not target:
                self.cmds.put(("toast", "No printer available. Add one in the Printers tab."))
                return
            try:
                printing.print_test_page(target)
                self.cmds.put(("toast", f"Test page sent to {target} ✔"))
            except Exception as e:
                self.cmds.put(("toast", f"Test page failed: {e}"))
        self.toast("Sending test page…")
        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- activity page
    def _build_activity(self, p):
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(p, text="Activity", font=f(26, True)).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 8))
        self.log_box = ctk.CTkTextbox(p, font=ctk.CTkFont(family="Consolas" if IS_WIN else "Menlo" if IS_MAC else "DejaVu Sans Mono", size=13), wrap="word",
                                      activate_scrollbars=False)
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 16))
        self.log_box.configure(state="disabled")
        self.log_box.bind("<Button-1>", lambda e: self.log_box.focus_set())  # so the arrow keys scroll it

    def _render_jobs(self):
        self._jobs_version = self.jobs.version
        lines = []
        for j in self.jobs.recent():
            mark = "✘" if not j.ok else "⏸" if j.kind == "held" else "⚠" if j.message else "✔"
            extra = f"  ({j.message})" if j.message else ""
            lines.append(f"{mark} {j.time}  {j.file}  →  {j.printer}  ×{j.copies}{extra}")
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("1.0", "\n".join(lines) or "Nothing printed yet. Share a file from your phone!")
        self.log_box.configure(state="disabled")

    # ---------------------------------------------------------------- settings page
    def _build_settings(self, p):
        p.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(p, text="Settings", font=f(26, True)).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 8))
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
        for i, (key, label) in enumerate([
                ("start_with_windows", f"Start TailPrint Time when I {'sign in to Windows' if IS_WIN else 'log in'}"),
                *([("start_minimized", f"Start hidden in the {'menu bar' if IS_MAC else 'system tray'}")]
                  if IS_WIN or IS_MAC else []),
                ("notifications", "Show a notification when something prints"),
                ("allow_lan", "Also allow phones on my home Wi-Fi (not just Tailscale)"),
                ("keep_awake", "Keep this computer awake while the server is running"),
                ("debug_log", "Save a debug log (for troubleshooting)")]):
            var = ctk.BooleanVar(value=bool(self.cfg.get(key)))
            self.sw[key] = var
            ctk.CTkSwitch(box, text=label, variable=var).grid(row=2 + i, column=0, columnspan=2, sticky="w",
                                                              padx=16, pady=6)
        if background.available():
            self.bg_var = ctk.BooleanVar(value=background.enabled())
            ctk.CTkSwitch(box, text="Print even before anyone signs in to Windows (needs admin approval)",
                          variable=self.bg_var, command=self.toggle_background).grid(
                row=8, column=0, columnspan=2, sticky="w", padx=16, pady=6)

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.grid(row=9, column=0, columnspan=2, sticky="w", padx=16, pady=(10, 16))
        ctk.CTkButton(row, text="Save", width=90, command=self.save_settings).pack(side="left", padx=(0, 8))
        if IS_WIN:
            ctk.CTkButton(row, text="Fix firewall", width=110, fg_color="gray40", hover_color="gray30",
                          command=self.fix_firewall).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="Open data folder", width=130, fg_color="gray40", hover_color="gray30",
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
        old = (self.cfg.get("port"), self.cfg.get("allow_lan"))
        old_awake = self.cfg.get("keep_awake")
        self.cfg.set(port=port, scale=self.scale_names[self.scale_var.get()],
                     **{k: bool(v.get()) for k, v in self.sw.items()})
        logs.apply(self.cfg.get("debug_log"), "tailprint.log")
        try:
            autostart.apply(self.cfg.get("start_with_windows"))
        except Exception as e:
            self.toast(f"Couldn't change startup setting: {e}")
        network_changed = old != (port, self.cfg.get("allow_lan"))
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
        if on:
            messagebox.showinfo(APP_NAME, "After approving, also turn on “Run unattended” in Tailscale "
                                          "(tray icon → Preferences), or Tailscale stays off until you sign in.")
        self.after(8000, lambda: self.bg_var.set(background.enabled()))  # show what really happened

    def fix_firewall(self):
        if not IS_WIN:
            return
        ok = firewall.allow(self.cfg.get("port"), self.cfg.get("allow_lan"))
        self.toast("Firewall rule updated ✔" if ok else "Couldn't update the firewall rule")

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
            self.ts, self._ts_busy, self._ts_checked = cmd[1], False, time.time()
        elif kind == "testpage":
            self.print_test_page()
        elif kind == "job":
            job = cmd[1]
            if self.cfg.get("notifications"):
                title, text = (("Held for pickup", f"{job.file} waits for its sender at {job.printer}")
                               if job.kind == "held"
                               else ("Check the printer", f"{job.file}: {job.message}") if job.ok and job.message
                               else ("Printed ✔", f"{job.file} → {job.printer}") if job.ok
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
            threading.Thread(target=lambda: self.cmds.put(("ts", netutil.tailscale_info())), daemon=True).start()
        self.after(500, self.poll)
