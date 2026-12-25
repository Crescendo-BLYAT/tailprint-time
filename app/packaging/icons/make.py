"""Redraws the desktop icons: the cup (tray) and the printer from the logo (window, taskbar, .exe, menus). Needs Pillow and Node with playwright.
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

def printer(small):
    # the logo's middle: steaming printer, and the page coming out with the red cup on it
    head = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 66 66" fill="none" '
            'stroke-linecap="round" stroke-linejoin="round">')
    if small:
        steam = ["M25 15C20 11 30 7 25 2", "M39 15C34 11 44 7 39 2"]; sw = 5.5; halo = 4
        feed, body, page = (18, 15, 28, 12), (3, 22, 58, 24), (15, 36, 34, 26)
    else:
        steam = ["M22 13C18 10 26 7 22 3", "M32 13C27 9 37 6 32 1.5", "M42 13C38 10 46 7 42 3"]; sw = 3.8; halo = 3.6
        feed, body, page = (18, 15, 28, 12), (4, 22, 56, 23), (16, 35, 32, 27)

    def box(r, rx, fill):  # a shape on its dark keyline
        x, y, w, h = r
        return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                f'stroke="{NAVY}" stroke-width="{halo}" paint-order="stroke"/>')

    out = [head]
    out += [f'<path d="{d}" stroke="{NAVY}" stroke-width="{sw+halo}"/>' for d in steam]
    out += [f'<path d="{d}" stroke="{AMBER}" stroke-width="{sw}"/>' for d in steam]
    out += [box(feed, 3, "#eafcff"), box(body, 7, CYAN)]
    x, y, w, _ = page
    out += [f'<path d="M{x-3} {y}H{x+w+3}" stroke="{NAVY}" stroke-width="{5 if small else 4}"/>',  # output slot
            box(page, 3, "#ffffff")]
    if small:
        out += [f'<path d="M22 44H38V48C38 54 35 57 30 57C25 57 22 54 22 48Z" fill="{RED}"/>',
                f'<path d="M38 47C45 46 45 54 36 53" stroke="{RED}" stroke-width="3.5"/>']
    else:
        out += [f'<path d="M51 28H54" stroke="{AMBER}" stroke-width="3.6"/>',  # power light
                f'<path d="M28 45C26 43 30 42 28 40M35 45C33 43 37 42 35 40" stroke="{AMBER}" stroke-width="2"/>',
                f'<path d="M23 47.5H39V50C39 55 36 57.5 31 57.5C26 57.5 23 55 23 50Z" fill="{RED}"/>',
                f'<path d="M39 49C45 48 45 55 37.5 54.5" stroke="{RED}" stroke-width="2.6"/>',
                f'<path d="M23 60H39" stroke="{CYAN}" stroke-width="2"/>']
    return "".join(out) + "</svg>"

def render(draw, sizes):
    with tempfile.TemporaryDirectory() as d:  # rendered by Chromium, through Node's playwright
        pathlib.Path(d, "big.svg").write_text(draw(False))
        pathlib.Path(d, "small.svg").write_text(draw(True))
        subprocess.run(["node", pathlib.Path(__file__).with_name("shot.js"), d], check=True)
        return {n: Image.open(f"{d}/{n}.png").convert("RGBA") for n in sizes}

def main(root):
    root = pathlib.Path(root)
    a = root / "app/tailprint/assets"
    (a / "cup.svg").write_text(svg(False) + "\n")
    (a / "printer.svg").write_text(printer(False) + "\n")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    cup, app = render(svg, sizes), render(printer, sizes)
    for name, im in (("tray", cup), ("icon", app)):  # every size is drawn on its own, not scaled down
        im[256].save(a / f"{name}.ico", sizes=[(n, n) for n in sizes], append_images=[im[n] for n in sizes[:-1]])
        im[256].save(a / f"{name}.png")
    for n in (48, 64, 128, 256):
        app[n].save(root / f"app/packaging/linux/icons/tailprint-time-{n}.png")

main(pathlib.Path(__file__).resolve().parents[3])
