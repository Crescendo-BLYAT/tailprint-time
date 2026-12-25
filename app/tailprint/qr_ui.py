"""Server window: a printer's QR sheet, and which way round its two-sided-by-hand stack comes out."""
import threading
from tkinter import filedialog

import customtkinter as ctk

from . import qrsheet
from .paths import asset
from .ui import fixed_window
from .util import IS_WIN

GREY = ("gray35", "gray65")


def open_qr(app, printer: str):
    win = ctk.CTkToplevel(app)
    win.title(f"QR for {printer}")
    fixed_window(win, 460, 640)
    win.transient(app)
    win.grid_columnconfigure(0, weight=1)

    page = qrsheet.make(printer)
    preview = ctk.CTkImage(light_image=page, dark_image=page, size=(255, 360))
    ctk.CTkLabel(win, text="", image=preview).grid(row=0, column=0, pady=(16, 8))
    ctk.CTkLabel(win, text="Put this sheet by the printer. A held job prints when its sender scans it.",
                 text_color=GREY, wraplength=400).grid(row=1, column=0, padx=20)

    row = ctk.CTkFrame(win, fg_color="transparent")
    row.grid(row=2, column=0, pady=12)

    def print_it():
        def work():
            try:
                qrsheet.print_sheet(printer)
                app.cmds.put(("toast", f"QR sheet sent to {printer} ✔"))
            except Exception as e:
                app.cmds.put(("toast", f"Couldn't print the QR sheet: {e}"))
        app.toast("Sending the QR sheet…")
        threading.Thread(target=work, daemon=True).start()
        win.destroy()

    def save_it():
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".png", filetypes=[("Picture", "*.png")],
                                            initialfile="TailPrint QR.png")
        if path:
            try:
                page.save(path)
                app.toast("QR sheet saved ✔")
            except OSError as e:
                app.toast(f"Couldn't save: {e}")

    ctk.CTkButton(row, text="Print it", width=120, command=print_it).pack(side="left", padx=6)
    ctk.CTkButton(row, text="Save picture…", width=130, fg_color="gray40", hover_color="gray30",
                  command=save_it).pack(side="left", padx=6)

    reverse = ctk.BooleanVar(value=printer in app.cfg.get("flip_reverse"))

    def set_reverse():
        others = [n for n in app.cfg.get("flip_reverse") if n != printer]
        app.cfg.set(flip_reverse=others + ([printer] if reverse.get() else []))

    ctk.CTkSwitch(win, text="Two-sided by hand: back sides in reverse order", variable=reverse,
                  command=set_reverse).grid(row=3, column=0, pady=(4, 0))
    ctk.CTkLabel(win, text="Leave off for printers that stack face up, such as the Epson L310. Turn it on if the "
                           "back sides land on the wrong sheets.", text_color=GREY, wraplength=400).grid(
        row=4, column=0, padx=20, pady=(4, 0))
    win.after(100, win.lift)
    if IS_WIN:      # CustomTkinter puts its own icon on a new window after 200 ms, so ours goes on later
        win.after(300, lambda: win.iconbitmap(str(asset("icon.ico"))))
