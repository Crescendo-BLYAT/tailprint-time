"""Draws the sidebar's sign (app/tailprint/assets/sign.png) from the full logo: the brick wall carried a little
past the picture's edges and faded to black in a circle, so no side is cut straight, on a black square whose
corners are rounded like the cards.
Needs Pillow and numpy. Run from anywhere:  python3 app/packaging/icons/sign.py
"""
import pathlib

import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[3]
wall = np.asarray(Image.open(ROOT / "android/app/src/main/res/drawable-nodpi/hero_logo.jpg").convert("RGB"))
width = wall.shape[0]
pad = round(width * 0.055)
wall = np.pad(wall, ((pad, pad), (pad, pad), (0, 0)), mode="reflect").astype(np.float32)
side = wall.shape[0]
y, x = np.ogrid[:side, :side]
r = np.hypot(x - (side - 1) / 2, y - (side - 1) / 2) / width       # 0.5 is the edge of the original picture

fade = np.clip((0.55 - r) / (0.55 - 0.465), 0, 1)
wall *= (fade * fade * (3 - 2 * fade))[..., None]                   # smooth, to black
sign = Image.fromarray(wall.round().astype(np.uint8), "RGB").resize((600, 600), Image.LANCZOS).convert("RGBA")
corners = Image.new("L", (2400, 2400), 0)                            # drawn large, then smoothed down
ImageDraw.Draw(corners).rounded_rectangle((0, 0, 2399, 2399), 316, fill=255)   # 24 dp at the size shown
sign.putalpha(corners.resize((600, 600), Image.LANCZOS))
sign.save(ROOT / "app/tailprint/assets/sign.png")
