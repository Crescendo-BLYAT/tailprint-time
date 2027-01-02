"""Server window, "Guests & web" page: the web print link and guest passes."""
import threading

import customtkinter as ctk
import qrcode

from . import devices, firewall, guests, webprint
from .theme import SUB, WARN, GoButton, header
from .ui import Scroll, short, tip_if_cut
from .util import IS_WIN, clip

GREY = SUB
HOURS = {"1 hour": 1, "4 hours": 4, "1 day": 24, "1 week": 168}
PRINTS = ["3", "10", "25", "100"]


def _font(size, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def build_guests(app, page):
    page.grid_columnconfigure(0, weight=1)
    page.grid_rowconfigure(1, weight=1)
    header(page, "Guests & web", row=0, column=0, pady=(18, 6))
    box = Scroll(page)
    box.grid(row=1, column=0, sticky="nsew", padx=12)
    box.grid_columnconfigure(0, weight=1)

    own = ctk.CTkFrame(box)
    own.grid(row=0, column=0, sticky="ew", padx=12, pady=6)
    own.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(own, text="Print from any browser", font=_font(16, True)).grid(row=0, column=0, sticky="w",
                                                                                padx=16, pady=(12, 0))
    ctk.CTkLabel(own, text="For your own iPhone, iPad or Chromebook on Tailscale. No app needed.",
                 text_color=GREY).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 12))
    ctk.CTkButton(own, text="Show code", width=110,
                  command=lambda: show_own()
                  ).grid(row=0, column=1, rowspan=2, padx=16)

    new = ctk.CTkFrame(box)
    new.grid(row=1, column=0, sticky="ew", padx=12, pady=6)
    new.grid_columnconfigure(1, weight=1)
    ctk.CTkLabel(new, text="Guest pass", font=_font(16, True)).grid(row=0, column=0, columnspan=4, sticky="w",
                                                                    padx=16, pady=(12, 0))
    ctk.CTkLabel(new, text="A visitor scans a code and prints. It ends by itself, and they never get your token.",
                 text_color=GREY).grid(row=1, column=0, columnspan=4, sticky="w", padx=16, pady=(0, 8))
    name = ctk.CTkEntry(new, placeholder_text="Who is it for?")
    name.grid(row=2, column=0, columnspan=2, sticky="ew", padx=(16, 8))
    hours = ctk.CTkOptionMenu(new, values=list(HOURS), width=110)
    hours.set("4 hours")
    hours.grid(row=2, column=2, padx=4)
    prints = ctk.CTkOptionMenu(new, values=[f"{n} prints" for n in PRINTS], width=110)
    prints.set("10 prints")
    prints.grid(row=2, column=3, padx=(4, 16))
    wifi = ctk.CTkSwitch(new, text="Guest connects over my home Wi-Fi" +
                                   (" (Windows may ask about the firewall)" if IS_WIN else ""))
    wifi.select()
    wifi.grid(row=3, column=0, columnspan=3, sticky="w", padx=16, pady=12)

    result = ctk.CTkFrame(box)
    result.grid_columnconfigure(1, weight=1)
    qr_lbl = ctk.CTkLabel(result, text="")
    qr_lbl.grid(row=0, column=0, rowspan=2, padx=16, pady=10)
    text = ctk.CTkLabel(result, text="", justify="left", anchor="w", wraplength=320)
    text.grid(row=0, column=1, sticky="sw", padx=(0, 16), pady=(16, 8))
    copy = ctk.CTkButton(result, text="Copy link", width=110)
    copy.grid(row=1, column=1, sticky="nw", pady=(0, 16))

    own_token = [None]   # set while the code for your own devices is on screen

    def show_own(reveal=True):
        token = devices.pairing_token()
        show(webprint.link(app.cfg, token, host=app._host()),
             "Your own device. The code contains a token for it, so don't share it.", reveal)
        own_token[0] = token

    def show(url, caption, reveal=True):
        own_token[0] = None
        qr = qrcode.QRCode(box_size=6, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")
        result._img = ctk.CTkImage(light_image=img, dark_image=img, size=(160, 160))
        qr_lbl.configure(image=result._img)
        text.configure(text=caption)
        copy.configure(command=lambda: app.copy(url, "Link copied"))
        result.grid(row=2, column=0, sticky="ew", padx=12, pady=6)
        if reveal:
            page.after(50, lambda: box.reveal(result))   # the code is under the form: bring it into view

    listing = ctk.CTkFrame(box, fg_color="transparent")
    listing.grid(row=3, column=0, sticky="ew", padx=12)
    listing.grid_columnconfigure(0, weight=1)
    drawn = [None]

    def show_pass(g):
        how = "on your Wi-Fi" if g.lan else "with Tailscale access"
        show(webprint.link(app.cfg, g.token, lan=g.lan, host=app._host()),
             f"{clip(g.name)}: scan with the camera, {how}.\n{g.jobs_left} print(s), {g.time_left()} left.")

    def revoke(g):
        guests.revoke(g.id)
        result.grid_remove()
        refresh()

    def refresh():
        live = guests.active()
        state = [(g.id, g.jobs_left, g.time_left()) for g in live]
        if state == drawn[0]:
            return
        drawn[0] = state
        for w in listing.winfo_children():
            w.destroy()
        for i, g in enumerate(live):
            card = ctk.CTkFrame(listing)
            card.grid(row=i, column=0, sticky="ew", pady=4)
            card.grid_columnconfigure(0, weight=1)
            shown = short(g.name, 240)
            label = ctk.CTkLabel(card, text=f"{shown}   ·   {g.jobs_left} print(s), {g.time_left()} left", anchor="w")
            label.grid(row=0, column=0, sticky="w", padx=16, pady=10)
            tip_if_cut(label, g.name, shown)
            ctk.CTkButton(card, text="Show code", width=90, command=lambda x=g: show_pass(x)).grid(row=0, column=1,
                                                                                                   padx=4)
            ctk.CTkButton(card, text="End", width=60, **WARN,
                          command=lambda x=g: revoke(x)).grid(row=0, column=2, padx=(4, 12))

    def create():
        g = guests.create(name.get() or "Guest", HOURS[hours.get()], int(prints.get().split()[0]),
                          lan=bool(wifi.get()))
        if g.lan and IS_WIN and not (app.cfg.get("allow_lan") or app.cfg.get("tailscale_gateway")):
            # the server still refuses everyone on Wi-Fi except holders of a live Wi-Fi pass
            port = app.cfg.get("port")
            threading.Thread(target=firewall.allow, args=(port, True), daemon=True).start()
        name.delete(0, "end")
        show_pass(g)
        refresh()

    GoButton(new, "Create pass", create, width=120, height=36).grid(row=3, column=3, padx=(4, 16), pady=12)

    def tick():
        refresh()
        if own_token[0] and own_token[0] != devices.pairing_token():
            show_own(reveal=False)  # that code now belongs to the device that used it
        page.after(3000, tick)
    tick()
