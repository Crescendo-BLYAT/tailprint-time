import queue
import threading
from pathlib import Path
from tkinter import PhotoImage, filedialog

import customtkinter as ctk

from . import CLIENT_NAME
from . import client as cl
from .about_ui import build_about
from .paths import asset
from .util import IS_WIN

GREY = ("gray35", "gray65")
FILETYPES = [("Printable files", " ".join(f"*{e}" for e in sorted(cl.SUPPORTED_EXT))), ("All files", "*.*")]
DUPLEX = {"Single-sided": "", "Two-sided (long edge)": "long", "Two-sided (short edge)": "short"}
PAPER = {"Printer default": "", "A4": "a4", "Letter": "letter", "Legal": "legal", "A5": "a5", "A3": "a3"}
ORIENT = {"Automatic": "", "Portrait": "portrait", "Landscape": "landscape"}


def f(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


class ClientApp(ctk.CTk):
    def __init__(self, files=(), delete_after=False):
        super().__init__()
        self.delete_after = delete_after
        self.cfg = cl.ClientConfig()
        self.q = queue.Queue()
        self.files = []
        self.printer_names = []
        self.busy = False
        self.title(CLIENT_NAME)
        self.geometry("820x720")
        self.minsize(760, 660)
        self.after(250, self._set_icon)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=16, pady=(12, 4))
        self._build_print(self.tabs.add("Print"))
        self._build_servers(self.tabs.add("Servers"))
        if IS_WIN:
            self._build_vprinter(self.tabs.add("Virtual printer"))
        build_about(self.tabs.add("About ☕"), "Client")
        self.status = ctk.CTkLabel(self, text="", anchor="w", text_color=GREY)
        self.status.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 10))

        self.add_files(files)
        self.refresh_servers()
        self.after(200, self.poll)

    # ------------------------------------------------------------ helpers
    def _set_icon(self):
        try:
            if IS_WIN:
                self.iconbitmap(str(asset("tray.ico")))
            else:
                self._icon_img = PhotoImage(file=str(asset("tray.png")))
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

    def say(self, text):
        self.status.configure(text=text)

    def current_server(self):
        try:
            return self.cfg.find(self.server_menu.get())
        except cl.ClientError:
            return None

    # ------------------------------------------------------------ print tab
    def _build_print(self, p):
        p.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(p, text="Server").grid(row=0, column=0, sticky="w", padx=(8, 12), pady=(10, 4))
        self.server_menu = ctk.CTkOptionMenu(p, values=["(no servers yet)"], command=self.on_server)
        self.server_menu.grid(row=0, column=1, sticky="ew", pady=(10, 4))
        ctk.CTkButton(p, text="↻", width=36, command=self.load_printers).grid(row=0, column=2, padx=8, pady=(10, 4))
        ctk.CTkLabel(p, text="Printer").grid(row=1, column=0, sticky="w", padx=(8, 12), pady=4)
        self.printer_menu = ctk.CTkOptionMenu(p, values=["-"])
        self.printer_menu.grid(row=1, column=1, sticky="ew", pady=4)

        head = ctk.CTkFrame(p, fg_color="transparent")
        head.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(12, 2))
        ctk.CTkLabel(head, text="Files", font=f(15, True)).pack(side="left", padx=8)
        ctk.CTkButton(head, text="Clear", width=70, fg_color="gray40", hover_color="gray30",
                      command=self.clear_files).pack(side="right", padx=8)
        ctk.CTkButton(head, text="Add files…", width=100, command=self.pick_files).pack(side="right")
        self.file_list = ctk.CTkScrollableFrame(p, height=140)
        self.file_list.grid(row=3, column=0, columnspan=3, sticky="ew", padx=4)
        self.file_list.grid_columnconfigure(0, weight=1)

        opts = ctk.CTkFrame(p)
        opts.grid(row=4, column=0, columnspan=3, sticky="ew", padx=4, pady=12)
        opts.grid_columnconfigure((1, 3), weight=1)
        ctk.CTkLabel(opts, text="Copies").grid(row=0, column=0, padx=12, pady=(12, 6), sticky="w")
        self.copies = ctk.CTkEntry(opts, width=70)
        self.copies.insert(0, "1")
        self.copies.grid(row=0, column=1, sticky="w", pady=(12, 6))
        ctk.CTkLabel(opts, text="Pages").grid(row=0, column=2, padx=12, pady=(12, 6), sticky="w")
        self.pages = ctk.CTkEntry(opts, placeholder_text="all (e.g. 1-3,5)")
        self.pages.grid(row=0, column=3, sticky="ew", padx=(0, 12), pady=(12, 6))
        ctk.CTkLabel(opts, text="Sides").grid(row=1, column=0, padx=12, pady=6, sticky="w")
        self.duplex_menu = ctk.CTkOptionMenu(opts, values=list(DUPLEX))
        self.duplex_menu.grid(row=1, column=1, sticky="ew", pady=6, padx=(0, 12))
        ctk.CTkLabel(opts, text="Paper").grid(row=1, column=2, padx=12, pady=6, sticky="w")
        self.paper_menu = ctk.CTkOptionMenu(opts, values=list(PAPER))
        self.paper_menu.grid(row=1, column=3, sticky="ew", padx=(0, 12), pady=6)
        ctk.CTkLabel(opts, text="Orientation").grid(row=2, column=0, padx=12, pady=(6, 12), sticky="w")
        self.orient_menu = ctk.CTkOptionMenu(opts, values=list(ORIENT))
        self.orient_menu.grid(row=2, column=1, sticky="ew", pady=(6, 12), padx=(0, 12))
        self.mono = ctk.CTkSwitch(opts, text="Black & white")
        self.mono.grid(row=2, column=3, sticky="w", pady=(6, 12))

        self.print_btn = ctk.CTkButton(p, text="Print 🖨", height=44, font=f(16, True), command=self.do_print)
        self.print_btn.grid(row=5, column=0, columnspan=3, sticky="ew", padx=4, pady=(4, 8))

    def pick_files(self):
        paths = filedialog.askopenfilenames(title="Choose files to print", filetypes=FILETYPES)
        self.add_files(paths)

    def add_files(self, paths):
        skipped = []
        for pth in paths:
            if Path(pth).suffix.lower() in cl.SUPPORTED_EXT:
                if pth not in self.files:
                    self.files.append(pth)
            else:
                skipped.append(Path(pth).name)
        if skipped:
            self.say(f"Can't print: {', '.join(skipped)}")
        self.render_files()

    def clear_files(self):
        self.files = []
        self.render_files()

    def remove_file(self, pth):
        self.files.remove(pth)
        self.render_files()

    def render_files(self):
        for w in self.file_list.winfo_children():
            w.destroy()
        if not self.files:
            ctk.CTkLabel(self.file_list, text="No files yet. Click “Add files…”", text_color=GREY).grid(pady=20)
            return
        for i, pth in enumerate(self.files):
            ctk.CTkLabel(self.file_list, text=Path(pth).name, anchor="w").grid(row=i, column=0, sticky="ew", padx=6)
            ctk.CTkButton(self.file_list, text="✕", width=30, fg_color="gray40", hover_color="#b03030",
                          command=lambda x=pth: self.remove_file(x)).grid(row=i, column=1, padx=4, pady=2)

    def options(self) -> dict:
        try:
            copies = max(1, min(99, int(self.copies.get() or 1)))
        except ValueError:
            raise cl.ClientError("Copies must be a number")
        return dict(printer=self.printer_menu.get() if self.printer_names else "", copies=copies,
                    duplex=DUPLEX[self.duplex_menu.get()], mono=bool(self.mono.get()),
                    paper=PAPER[self.paper_menu.get()], pages=self.pages.get().strip(),
                    orientation=ORIENT[self.orient_menu.get()])

    def do_print(self):
        if self.busy:
            return
        server = self.current_server()
        if not server:
            self.say("Add a server first (Servers tab).")
            self.tabs.set("Servers")
            return
        if not self.files:
            self.say("Add some files first.")
            return
        try:
            opts = self.options()
        except cl.ClientError as e:
            self.say(str(e))
            return
        self.busy = True
        self.print_btn.configure(state="disabled")
        files = list(self.files)

        def work():
            for i, fp in enumerate(files, 1):
                self.q.put(("status", f"Sending {i}/{len(files)}: {Path(fp).name}…"))
                try:
                    cl.print_file(server, fp, **opts)
                except cl.ClientError as e:
                    self.q.put(("done", False, f"✘ {Path(fp).name}: {e}"))
                    return
            self.q.put(("done", True, f"✔ Sent {len(files)} file(s) to {opts['printer'] or 'the default printer'}"))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ server selection
    def refresh_servers(self):
        servers = self.cfg.servers()
        names = [s.name for s in servers]
        self.server_menu.configure(values=names or ["(no servers yet)"])
        if names:
            want = self.cfg.data.get("last_server") or self.cfg.data.get("default")
            self.server_menu.set(want if want in names else names[0])
            self.load_printers()
        else:
            self.server_menu.set("(no servers yet)")
            self.printer_names = []
            self.printer_menu.configure(values=["-"])
            self.printer_menu.set("-")
            self.tabs.set("Servers")
        self.render_servers()

    def on_server(self, name):
        self.cfg.data["last_server"] = name
        self.cfg.save()
        self.load_printers()

    def load_printers(self):
        server = self.current_server()
        if not server:
            return
        self.say(f"Connecting to {server.name}…")

        def work():
            try:
                names, default = cl.list_printers(server)
                self.q.put(("printers", server.name, names, default))
            except cl.ClientError as e:
                self.q.put(("status", f"✘ {e}"))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ servers tab
    def _build_servers(self, p):
        p.grid_columnconfigure(0, weight=1)
        self.server_list = ctk.CTkScrollableFrame(p, height=170)
        self.server_list.grid(row=0, column=0, sticky="ew", padx=4, pady=(6, 8))
        self.server_list.grid_columnconfigure(0, weight=1)

        form = ctk.CTkFrame(p)
        form.grid(row=1, column=0, sticky="ew", padx=4, pady=4)
        form.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(form, text="Add a server", font=f(15, True)).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(form, text="Copy the pairing link from the server's Status tab (or `tailprint-time-server info`).",
                     text_color=GREY, anchor="w").grid(row=1, column=0, columnspan=2, sticky="w", padx=12)
        self.link_entry = ctk.CTkEntry(form, placeholder_text="tailprint://pair?name=…&url=…&token=…")
        self.link_entry.grid(row=2, column=0, sticky="ew", padx=(12, 6), pady=6)
        ctk.CTkButton(form, text="Add from link", width=120, command=self.add_from_link).grid(row=2, column=1,
                                                                                               padx=(0, 12), pady=6)
        ctk.CTkLabel(form, text="…or enter it by hand", text_color=GREY, anchor="w").grid(
            row=3, column=0, sticky="w", padx=12, pady=(8, 0))
        manual = ctk.CTkFrame(form, fg_color="transparent")
        manual.grid(row=4, column=0, columnspan=2, sticky="ew", padx=6, pady=(2, 12))
        manual.grid_columnconfigure((0, 1, 2), weight=1)
        self.m_name = ctk.CTkEntry(manual, placeholder_text="Name (e.g. Laptop)")
        self.m_url = ctk.CTkEntry(manual, placeholder_text="Address (host:8631)")
        self.m_token = ctk.CTkEntry(manual, placeholder_text="Token")
        for i, w in enumerate((self.m_name, self.m_url, self.m_token)):
            w.grid(row=0, column=i, sticky="ew", padx=6)
        ctk.CTkButton(manual, text="Add", width=70, command=self.add_manual).grid(row=0, column=3, padx=6)

    def render_servers(self):
        for w in self.server_list.winfo_children():
            w.destroy()
        servers = self.cfg.servers()
        if not servers:
            ctk.CTkLabel(self.server_list, text="No servers yet.", text_color=GREY).grid(pady=20)
        for i, s in enumerate(servers):
            info = ctk.CTkFrame(self.server_list, fg_color="transparent")
            info.grid(row=i, column=0, sticky="w", padx=6, pady=4)
            ctk.CTkLabel(info, text=s.name, font=f(14, True), anchor="w").pack(anchor="w")
            ctk.CTkLabel(info, text=s.url, text_color=GREY, anchor="w").pack(anchor="w")
            ctk.CTkButton(self.server_list, text="Test", width=60,
                          command=lambda x=s: self.test_server(x)).grid(row=i, column=1, padx=4)
            ctk.CTkButton(self.server_list, text="Remove", width=70, fg_color="gray40", hover_color="#b03030",
                          command=lambda x=s: self.remove_server(x)).grid(row=i, column=2, padx=4)

    def add_from_link(self):
        try:
            self._verify_and_add(cl.parse_pair_link(self.link_entry.get()))
        except cl.ClientError as e:
            self.say(f"✘ {e}")

    def add_manual(self):
        name, url, token = self.m_name.get().strip(), self.m_url.get().strip(), self.m_token.get().strip()
        if not (name and url and token):
            self.say("Fill in name, address and token.")
            return
        self._verify_and_add(cl.Server(name, url, token))

    def _verify_and_add(self, server):
        self.say(f"Checking {server.name}…")

        def work():
            try:
                names, _ = cl.list_printers(server)
                self.q.put(("added", server, len(names)))
            except cl.ClientError as e:
                self.q.put(("status", f"✘ {e}"))
        threading.Thread(target=work, daemon=True).start()

    def test_server(self, server):
        self.say(f"Testing {server.name}…")

        def work():
            try:
                names, _ = cl.list_printers(server)
                self.q.put(("status", f"✔ {server.name}: {len(names)} printer(s): {', '.join(names)}"))
            except cl.ClientError as e:
                self.q.put(("status", f"✘ {server.name}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def remove_server(self, server):
        self.cfg.remove(server.name)
        self.refresh_servers()
        self.say(f"Removed {server.name}")

    # ------------------------------------------------------------ virtual printer tab (Windows)
    def _build_vprinter(self, p):
        p.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(p, text="Print from any Windows app", font=f(17, True), anchor="w").grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(p, anchor="w", justify="left", wraplength=640, text_color=GREY,
                     text="Adds a printer called “TailPrint Time” to Windows. Choose it in the Print dialog of Word, "
                          "Chrome, Photos… and the job opens here so you can pick the server and printer. "
                          "A small helper in the system tray catches the jobs, so keep it running."
                     ).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 10))
        self.vp_status = ctk.CTkLabel(p, text="Checking…", anchor="w", font=f(14, True))
        self.vp_status.grid(row=2, column=0, sticky="w", padx=12, pady=4)
        self.vp_auto = ctk.CTkSwitch(p, text="Skip this window: send straight to my default server & printer",
                                     command=self._toggle_auto)
        if self.cfg.data.get("agent_auto"):
            self.vp_auto.select()
        self.vp_auto.grid(row=3, column=0, sticky="w", padx=12, pady=8)
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.grid(row=4, column=0, sticky="w", padx=8, pady=8)
        for text, cmd, color in (("Install / repair printer…", self._vp_install, None),
                                 ("Send a test page", self._vp_test, "gray40"),
                                 ("Remove printer…", self._vp_remove, "gray40"),
                                 ("Start helper", self._vp_start_agent, "gray40")):
            kw = {"fg_color": color, "hover_color": "gray30"} if color else {}
            ctk.CTkButton(row, text=text, command=cmd, **kw).pack(side="left", padx=4)
        ctk.CTkLabel(p, anchor="w", justify="left", wraplength=640, text_color=GREY,
                     text="Installing needs administrator approval (a Windows prompt appears)."
                     ).grid(row=5, column=0, sticky="w", padx=12)
        self._vp_refresh()

    def _toggle_auto(self):
        self.cfg.data["agent_auto"] = bool(self.vp_auto.get())
        self.cfg.save()

    def _vp_refresh(self):
        from . import printer_win

        def work():
            st = printer_win.status()
            text = {"installed": "✔ The “TailPrint Time” printer is installed",
                    "missing": "✘ Not installed yet. Click “Install / repair printer…”"}.get(st, "Couldn't check the printer")
            self.q.put(("vp_status", text))
        threading.Thread(target=work, daemon=True).start()

    def _vp_install(self):
        from . import printer_win
        self.say("Waiting for administrator approval…" if printer_win.install() else "Install was cancelled")
        self.after(6000, self._vp_refresh)

    def _vp_remove(self):
        from . import printer_win
        printer_win.remove()
        self.after(6000, self._vp_refresh)

    def _vp_test(self):
        from . import printer_win

        def work():
            try:
                printer_win.send_test_page()
                self.q.put(("status", "Test page sent. A print window should appear in a moment."))
            except Exception as e:
                self.q.put(("status", f"✘ Test failed: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _vp_start_agent(self):
        import subprocess
        import sys
        subprocess.Popen([sys.executable, "--agent"] if getattr(sys, "frozen", False)
                         else [sys.executable, "-m", "tailprint.client_gui_main", "--agent"], close_fds=True)
        self.say("Helper started (look for the cup in the system tray).")

    # ------------------------------------------------------------ main loop
    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "status":
                    self.say(msg[1])
                elif kind == "done":
                    self.busy = False
                    self.print_btn.configure(state="normal")
                    self.say(msg[2])
                    if msg[1]:
                        self.cfg.data["last_printer"][self.server_menu.get()] = self.printer_menu.get()
                        self.cfg.save()
                        if self.delete_after:      # job came from the virtual printer: tidy up the temp PDF
                            for fp in self.files:
                                try:
                                    Path(fp).unlink()
                                except OSError:
                                    pass
                        self.clear_files()
                elif kind == "vp_status":
                    self.vp_status.configure(text=msg[1])
                elif kind == "printers":
                    _, sname, names, default = msg
                    if sname == self.server_menu.get():
                        self.printer_names = names
                        self.printer_menu.configure(values=names or ["-"])
                        last = self.cfg.data["last_printer"].get(sname)
                        self.printer_menu.set(last if last in names else (default or (names[0] if names else "-")))
                        self.say(f"Connected to {sname}" if names else f"{sname} has no printers enabled")
                elif kind == "added":
                    _, server, n = msg
                    self.cfg.add(server)
                    self.cfg.data["last_server"] = server.name
                    self.cfg.save()
                    self.link_entry.delete(0, "end")
                    for e in (self.m_name, self.m_url, self.m_token):
                        e.delete(0, "end")
                    self.refresh_servers()
                    self.tabs.set("Print")
                    self.say(f"✔ Added {server.name} ({n} printer(s))")
        except queue.Empty:
            pass
        self.after(200, self.poll)
