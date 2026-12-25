"""Server window, "Devices" page: who has paired, and removing the ones you no longer use."""
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageDraw

from . import APP_NAME, devices

GREY = ("#70707F", "#9696A6")
CARD = ("#FFFFFF", "#18181E")
TEXT = ("#181820", "#F5F5FA")
CHIP = ("#E7E4EF", "#26262E")
RED = "#F25C6A"


def _font(size, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def _tile(kind: str) -> ctk.CTkImage:
    """A gradient rounded square with a white phone, globe or laptop. Drawn large, so it stays sharp on 3K."""
    s = 192
    top, bottom = {"phone": ((25, 205, 245), (46, 120, 255)), "web": ((255, 142, 56), (255, 84, 120)),
                   "computer": ((61, 220, 151), (18, 165, 140))}[kind]
    ramp = Image.new("RGB", (2, 2))
    mid = tuple((a + b) // 2 for a, b in zip(top, bottom))
    ramp.putdata([top, mid, mid, bottom])
    img = ramp.resize((s, s), Image.BILINEAR).convert("RGBA")
    d, white, line = ImageDraw.Draw(img), "white", 11
    if kind == "phone":
        d.rounded_rectangle((62, 36, 130, 156), 16, outline=white, width=line)
        d.line((84, 137, 108, 137), fill=white, width=9)
    elif kind == "web":
        d.ellipse((42, 42, 150, 150), outline=white, width=line)
        d.ellipse((72, 42, 120, 150), outline=white, width=8)
        d.line((46, 96, 146, 96), fill=white, width=8)
    else:
        d.rounded_rectangle((48, 52, 144, 122), 10, outline=white, width=line)
        d.rounded_rectangle((30, 132, 162, 147), 7, fill=white)
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, s - 1, s - 1), 56, fill=255)
    img.putalpha(mask)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(46, 46))


def _icon_for(kind: str) -> str:
    if kind in ("Android app", "iPhone or iPad app"):
        return "phone"
    return "web" if kind == "Web browser" else "computer"


def _chip(parent, text, command=None, width=96):
    """The small rounded button of the design: quiet until the pointer is on it, then red."""
    return ctk.CTkButton(parent, text=text, width=width, height=32, corner_radius=16, fg_color=CHIP, text_color=TEXT,
                      hover_color=("#FAD3D7", "#5A2A31"), font=_font(13, True), command=command)


def build_devices(app, page):
    page.grid_columnconfigure(0, weight=1)
    page.grid_rowconfigure(3, weight=1)
    head = ctk.CTkFrame(page, fg_color="transparent")
    head.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 2))
    ctk.CTkLabel(head, text="Devices", font=_font(26, True)).pack(side="left")
    count = ctk.CTkLabel(head, text="", font=_font(13, True), fg_color=CHIP, corner_radius=12, height=24)
    ctk.CTkLabel(page, text="Remove one and it can't print until you pair it again.",
                 text_color=GREY, justify="left", anchor="w", wraplength=500).grid(row=1, column=0, sticky="w",
                                                                                  padx=24, pady=(0, 10))

    old = ctk.CTkFrame(page, fg_color=("#FFF1E2", "#2E2318"), corner_radius=18)
    old.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(old, text="The old shared token still works. Pair your devices again, then turn it off. That also "
                           "cuts off any old device that isn't listed.", justify="left", anchor="w",
                 wraplength=350, text_color=("#8A4B08", "#FFB86B")).grid(row=0, column=0, sticky="w",
                                                                         padx=16, pady=10)

    listing = ctk.CTkScrollableFrame(page, fg_color="transparent")
    listing.grid(row=3, column=0, sticky="nsew", padx=(18, 18), pady=(0, 6))
    listing.grid_columnconfigure(0, weight=1)
    tiles = {k: _tile(k) for k in ("phone", "web", "computer")}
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

    ctk.CTkButton(old, text="Turn off…", width=96, height=32, corner_radius=16, command=turn_off).grid(
        row=0, column=1, padx=14)
    every = _chip(head, "Remove all…", remove_all, width=110)

    theme = ctk.ThemeManager.theme["CTkScrollbar"]
    bar, bar_hover = theme["button_color"], theme["button_hover_color"]
    blank = app.cget("fg_color")

    def fit_scrollbar():  # only drawn when the list is longer than the page
        long = listing.winfo_reqheight() > listing._parent_canvas.winfo_height() > 1
        listing.configure(scrollbar_button_color=bar if long else blank,
                          scrollbar_button_hover_color=bar_hover if long else blank)
        if not long:
            listing._parent_canvas.yview_moveto(0)

    def add_card(i, d, name, details):
        card = ctk.CTkFrame(listing, fg_color=CARD, corner_radius=20)
        card.grid(row=i, column=0, sticky="ew", padx=(6, 6), pady=5)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text="", image=tiles[_icon_for(d.kind)]).grid(row=0, column=0, padx=(14, 12), pady=14)
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.grid(row=0, column=1, sticky="w", pady=10)
        title = ctk.CTkFrame(info, fg_color="transparent")
        title.pack(anchor="w")
        ctk.CTkLabel(title, text=name, font=_font(16, True), text_color=TEXT, height=22).pack(side="left")
        if d.shared:
            ctk.CTkLabel(title, text="old token", font=_font(11, True), height=20, corner_radius=10,
                         fg_color=("#FFE3C4", "#4A3017"), text_color=("#8A4B08", "#FFB86B")).pack(side="left", padx=8)
        for line in details:
            ctk.CTkLabel(info, text=line, font=_font(12), text_color=GREY, height=18, anchor="w").pack(anchor="w")
        _chip(card, "Remove", lambda: remove(d, name), width=88).grid(row=0, column=2, padx=14)

    def refresh():
        rows = [(d, *devices.describe(d, app.ts.peers)) for d in devices.devices()]
        shared = devices.shared_on()
        state = (shared, [(d.id, name, details) for d, name, details in rows])
        if state == drawn[0]:
            return
        drawn[0] = state
        if shared:
            old.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 6))
        else:
            old.grid_remove()
        for w in listing.winfo_children():
            w.destroy()
        if rows:
            count.configure(text=f"  {len(rows)}  ")
            count.pack(side="left", padx=10, pady=(4, 0))
            every.pack(side="right")
        else:
            count.pack_forget()
            every.pack_forget()
            ctk.CTkLabel(listing, text="", image=tiles["phone"]).grid(pady=(36, 8))
            ctk.CTkLabel(listing, text="No devices yet. Scan the code on the Status page.", text_color=GREY).grid()
        for i, row in enumerate(rows):
            add_card(i, *row)

    def tick():
        try:
            refresh()
            fit_scrollbar()  # the page may not have had its size yet when the list was drawn
        finally:
            page.after(2000, tick)
    tick()
