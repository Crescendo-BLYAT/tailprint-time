"""Shared 'About / Support' page for the desktop GUIs."""
import webbrowser

import customtkinter as ctk
from PIL import Image

from . import APP_NAME, LINKS, __version__
from .paths import asset
from .theme import QUIET, SUB, header

GREY = SUB


def build_about(page, subtitle: str, check_updates=None):
    page.grid_columnconfigure(0, weight=1)
    header(page, "About", row=0, column=0, pady=(18, 8))
    card = ctk.CTkFrame(page)
    card.grid(row=1, column=0, sticky="ew", padx=24, pady=6)
    card.grid_columnconfigure(1, weight=1)

    logo = Image.open(asset("logo.png"))
    page._logo = ctk.CTkImage(light_image=logo, dark_image=logo, size=(120, 120))
    ctk.CTkLabel(card, text="", image=page._logo).grid(row=0, column=0, rowspan=4, padx=20, pady=20)
    ctk.CTkLabel(card, text=f"{APP_NAME} {subtitle}", font=ctk.CTkFont(size=20, weight="bold"),
                 anchor="w").grid(row=0, column=1, sticky="sw", pady=(20, 0))
    ctk.CTkLabel(card, text=f"Version {__version__}  ·  made by Crescendo_BLYAT", text_color=GREY,
                 anchor="w").grid(row=1, column=1, sticky="w")
    ctk.CTkLabel(card, anchor="w", justify="left", wraplength=470, text_color=GREY,
                 text="Print from your phone or any computer to a printer anywhere, over Tailscale. "
                      "Free to use. If it saves you a trip to the printer, you can buy me a coffee."
                 ).grid(row=2, column=1, sticky="nw", pady=(4, 20), padx=(0, 20))
    if check_updates:
        ctk.CTkButton(card, text="Check for updates", width=150, command=check_updates,
                      **QUIET).grid(row=3, column=1, sticky="w", pady=(0, 20))

    row = ctk.CTkFrame(page, fg_color="transparent")
    row.grid(row=2, column=0, sticky="w", padx=24, pady=14)
    page._logo_buttons = []
    for key, height in (("kofi", 36), ("paypal", 30), ("reddit", 32)):
        img = Image.open(asset(f"logo_{key}.png"))
        w = round(img.width * height / img.height)
        ci = ctk.CTkImage(light_image=img, dark_image=img, size=(w, height))
        btn = ctk.CTkButton(row, text="", image=ci, width=max(w + 44, 150), height=58, corner_radius=16,
                            fg_color="#FFFFFF", hover_color="#E4ECF6", border_width=1, border_color="#D5DBE4",
                            command=lambda u=LINKS[{"kofi": "Ko-fi", "paypal": "PayPal", "reddit": "Reddit"}[key]]:
                            webbrowser.open(u))
        btn.pack(side="left", padx=(0, 12))
        page._logo_buttons.append((btn, ci))
    ctk.CTkLabel(page, anchor="w", justify="left", text_color=GREY,
                 text="Donations: ko-fi.com/coffeetime_with_crescendo  ·  paypal.me/CrescendoCoffeeTime\n"
                      "Help and questions: reddit.com/r/CrescendoTime").grid(row=3, column=0, sticky="w", padx=26, pady=(4, 0))
