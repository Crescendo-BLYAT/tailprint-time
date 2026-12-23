"""Shared 'About / Support' page for the desktop GUIs."""
import webbrowser

import customtkinter as ctk
from PIL import Image

from . import APP_NAME, LINKS, __version__
from .paths import asset

GREY = ("gray35", "gray65")


def build_about(page, subtitle: str):
    page.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(page, text="About", font=ctk.CTkFont(size=26, weight="bold")).grid(
        row=0, column=0, sticky="w", padx=24, pady=(20, 8))
    card = ctk.CTkFrame(page)
    card.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
    card.grid_columnconfigure(1, weight=1)

    logo = Image.open(asset("logo.png"))
    page._logo = ctk.CTkImage(light_image=logo, dark_image=logo, size=(120, 120))
    ctk.CTkLabel(card, text="", image=page._logo).grid(row=0, column=0, rowspan=3, padx=20, pady=20)
    ctk.CTkLabel(card, text=f"{APP_NAME} {subtitle}", font=ctk.CTkFont(size=20, weight="bold"),
                 anchor="w").grid(row=0, column=1, sticky="sw", pady=(20, 0))
    ctk.CTkLabel(card, text=f"Version {__version__}  ·  made by Crescendo", text_color=GREY,
                 anchor="w").grid(row=1, column=1, sticky="w")
    ctk.CTkLabel(card, anchor="w", justify="left", wraplength=470, text_color=GREY,
                 text="Print from your phone or any computer to a printer anywhere, over Tailscale. "
                      "Free to use. If it saves you a trip to the printer, you can buy me a coffee ☕"
                 ).grid(row=2, column=1, sticky="nw", pady=(4, 20), padx=(0, 20))

    row = ctk.CTkFrame(page, fg_color="transparent")
    row.grid(row=2, column=0, sticky="w", padx=24, pady=14)
    for label, key, color, hover in (("☕  Ko-fi", "Ko-fi", "#29abe0", "#1d8fbd"),
                                     ("PayPal", "PayPal", "#0070ba", "#005a96"),
                                     ("Reddit", "Reddit", "#ff4500", "#d93a00")):
        ctk.CTkButton(row, text=label, width=130, height=38, fg_color=color, hover_color=hover,
                      command=lambda u=LINKS[key]: webbrowser.open(u)).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(page, anchor="w", justify="left", text_color=GREY,
                 text="Donations: ko-fi.com/coffeetime_with_crescendo  ·  paypal.me/CrescendoCoffeeTime\n"
                      "Reddit: u/Crescendo_BLYAT").grid(row=3, column=0, sticky="w", padx=26, pady=(4, 0))
