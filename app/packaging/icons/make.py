"""Redraws the desktop cup icon (tray, window, taskbar, Linux menu). Needs Pillow and Node with playwright.
Run from anywhere:  python3 app/packaging/icons/make.py
"""
import sys, pathlib, subprocess, tempfile
from PIL import Image

NAVY, CYAN, RED, AMBER = "#082331", "#19d3f0", "#ff2f45", "#ffa81f"

def svg(small):
    # everything sits on a 64x64 grid; the small version has two thicker steam curls
    if small:
        steam = ["M22 20C16 14 28 11 22 4", "M37 20C31 14 43 11 37 4"]; sw = 6.5; wall = 6.5
    else:
        steam = ["M18 19C13 14 23 11 18 6", "M29 19C23 13 35 9 29 3", "M40 19C35 14 45 11 40 6"]; sw = 4.6; wall = 5
    body = "M8 26H48V36C48 47 40 53 28 53C16 53 8 47 8 36Z"
    handle = "M47 30H50C62 30 61 46 45 45"
    saucer = "M9 59H47"
    halo = 5 if small else 4.4
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -2 66 66" fill="none" stroke-linecap="round" stroke-linejoin="round">']
    # dark keyline first, so the neon colours still read on a light taskbar
    out += [f'<path d="{d}" stroke="{NAVY}" stroke-width="{sw+halo}"/>' for d in steam]
    out += [f'<path d="{body}" stroke="{NAVY}" stroke-width="{wall+halo}" fill="{NAVY}"/>',
            f'<path d="{handle}" stroke="{NAVY}" stroke-width="{wall+halo}"/>',
            f'<path d="{saucer}" stroke="{NAVY}" stroke-width="{wall+halo-0.6}"/>']
    out += [f'<path d="{d}" stroke="{AMBER}" stroke-width="{sw}"/>' for d in steam]
    out += [f'<path d="{handle}" stroke="{CYAN}" stroke-width="{wall}"/>',
            f'<path d="{body}" fill="{RED}" stroke="{CYAN}" stroke-width="{wall}"/>',
            f'<path d="{saucer}" stroke="{CYAN}" stroke-width="{wall-0.6}"/>']
    if not small:  # a highlight on the glass
        out.append('<path d="M15 34C15 41 18 45 22 46.5" stroke="#ffd3d8" stroke-width="3"/>')
    return "".join(out) + "</svg>"

def main(root):
    root = pathlib.Path(root)
    a = root / "app/tailprint/assets"
    (a / "cup.svg").write_text(svg(False) + "\n")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    with tempfile.TemporaryDirectory() as d:  # rendered by Chromium, through Node's playwright
        pathlib.Path(d, "big.svg").write_text(svg(False))
        pathlib.Path(d, "small.svg").write_text(svg(True))
        subprocess.run(["node", pathlib.Path(__file__).with_name("shot.js"), d], check=True)
        im = {n: Image.open(f"{d}/{n}.png").convert("RGBA") for n in sizes}
    for name in ("tray.ico", "icon.ico"):  # every size is drawn on its own, not scaled down
        im[256].save(a / name, sizes=[(n, n) for n in sizes], append_images=[im[n] for n in sizes[:-1]])
    im[256].save(a / "tray.png")
    for n in (48, 64, 128, 256):
        im[n].save(root / f"app/packaging/linux/icons/tailprint-time-{n}.png")

main(pathlib.Path(__file__).resolve().parents[3])
