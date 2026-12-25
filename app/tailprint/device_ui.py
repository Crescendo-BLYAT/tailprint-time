"""Server window, "Devices" page: who has paired, and removing the ones you no longer use."""
from tkinter import messagebox

import customtkinter as ctk

from . import APP_NAME, devices

GREY = ("gray35", "gray65")


def _font(size, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def build_devices(app, page):
    page.grid_columnconfigure(0, weight=1)
    page.grid_rowconfigure(3, weight=1)
    ctk.CTkLabel(page, text="Devices", font=_font(26, True)).grid(row=0, column=0, sticky="w", padx=24, pady=(20, 2))
    ctk.CTkLabel(page, text="Everything that has connected with its own token. Remove one and it can't print until "
                            "you pair it again. Guest passes are on the Guests & web page.",
                 text_color=GREY, justify="left", anchor="w", wraplength=500).grid(row=1, column=0, sticky="w",
                                                                                  padx=24, pady=(0, 8))

    old = ctk.CTkFrame(page)
    old.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(old, text="The old shared token still works. Pair your devices again, then turn it off. That also "
                           "cuts off any old device that isn't listed.", justify="left", anchor="w",
                 wraplength=360, text_color="#d9a400").grid(row=0, column=0, sticky="w", padx=16, pady=12)

    listing = ctk.CTkScrollableFrame(page)
    listing.grid(row=3, column=0, sticky="nsew", padx=24, pady=(0, 8))
    listing.grid_columnconfigure(0, weight=1)
    drawn = [None]

    def turn_off():
        if messagebox.askyesno(APP_NAME, "Turn off the old shared token?\n\nEvery device still using it stops "
                                         "printing until it scans the new code."):
            devices.turn_off_shared()
            app.toast("Old token turned off ✔")
            refresh()

    def remove(d, name):
        if d.shared:  # they all hold the same secret, so there's no removing just one
            turn_off()
        elif messagebox.askyesno(APP_NAME, f"Remove {name}?\n\nIt can't print again until you pair it again."):
            devices.remove(d.id)
            app.toast(f"Removed {name} ✔")
            refresh()

    def remove_all():
        if messagebox.askyesno(APP_NAME, "Remove every device? All of them will have to pair again."):
            devices.remove_all()
            app.toast("All devices removed. Pair again from the Status page.")
            refresh()

    ctk.CTkButton(old, text="Turn off…", width=100, command=turn_off).grid(row=0, column=1, padx=16)
    ctk.CTkButton(page, text="Remove all…", width=110, fg_color="gray40", hover_color="#b03030",
                  command=remove_all).grid(row=4, column=0, sticky="w", padx=24, pady=(0, 8))

    def refresh():
        rows = [(d, *devices.describe(d, app.ts.peers)) for d in devices.devices()]
        shared = devices.shared_on()
        state = (shared, [(d.id, name, details) for d, name, details in rows])
        if state == drawn[0]:
            return
        drawn[0] = state
        if shared:
            old.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 8))
        else:
            old.grid_remove()
        for w in listing.winfo_children():
            w.destroy()
        if not rows:
            ctk.CTkLabel(listing, text="No devices yet. Scan the code on the Status page.",
                         text_color=GREY).grid(pady=30)
        for i, (d, name, details) in enumerate(rows):
            card = ctk.CTkFrame(listing)
            card.grid(row=i, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(card, text=name, font=_font(15, True), anchor="w").grid(row=0, column=0, sticky="w",
                                                                                 padx=12, pady=(8, 0))
            ctk.CTkLabel(card, text=details, text_color=GREY, anchor="w", justify="left",
                         wraplength=370).grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))
            ctk.CTkButton(card, text="Remove", width=80, fg_color="gray40", hover_color="#b03030",
                          command=lambda x=d, n=name: remove(x, n)).grid(row=0, column=1, rowspan=2, padx=12)

    def tick():
        try:
            refresh()
        finally:
            page.after(2000, tick)
    tick()
