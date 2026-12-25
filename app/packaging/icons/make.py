"""Redraws the icons from the middle of the logo: the printer and its page with the red cup
(desktop tray, window, taskbar, .exe, menus, and the white Android notification icon). Needs Pillow and Node with playwright.
Run from anywhere:  python3 app/packaging/icons/make.py
"""
import sys, pathlib, subprocess, tempfile
from PIL import Image

NAVY, CYAN, RED, AMBER = "#082331", "#19d3f0", "#ff2f45", "#ffa81f"
ANDROID = {"mdpi": 24, "hdpi": 36, "xhdpi": 48, "xxhdpi": 72, "xxxhdpi": 96}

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

def silhouette(_small):
    # Android paints notification icons in one colour, so only the shape counts: the cup is cut out of the page
    steam = "".join(f'<path d="{d}" stroke="#fff" stroke-width="5"/>' for d in
                    ("M25 14C20 10 30 7 25 2.5", "M39 14C34 10 44 7 39 2.5"))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none" stroke-linecap="round" '
            'stroke-linejoin="round"><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64">'
            '<rect width="64" height="64" fill="#fff"/><rect x="11" y="31" width="42" height="33" rx="5" fill="#000"/>'
            f'</mask>{steam}<rect x="2" y="19" width="60" height="26" rx="7" fill="#fff" mask="url(#m)"/>'
            '<path fill="#fff" fill-rule="evenodd" d="M16 35H48V60Q48 63 45 63H19Q16 63 16 60Z'
            'M22 43V48C22 54 26 57 30.5 57C34 57 36.5 55.5 38 53C43 54 46 51 45 47C44.3 44 41.5 43 39 43Z'
            'M39 47C42.5 46.5 42.5 50.5 39 50Z"/></svg>')

def render(draw, sizes):
    with tempfile.TemporaryDirectory() as d:  # rendered by Chromium, through Node's playwright
        pathlib.Path(d, "big.svg").write_text(draw(False))
        pathlib.Path(d, "small.svg").write_text(draw(True))
        subprocess.run(["node", pathlib.Path(__file__).with_name("shot.js"), d], check=True)
        return {n: Image.open(f"{d}/{n}.png").convert("RGBA") for n in sizes}

def main(root):
    root = pathlib.Path(root)
    a = root / "app/tailprint/assets"
    (a / "printer.svg").write_text(printer(False) + "\n")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    app = render(printer, sizes)  # every size is drawn on its own, not scaled down
    app[256].save(a / "icon.ico", sizes=[(n, n) for n in sizes], append_images=[app[n] for n in sizes[:-1]])
    for name in ("icon.png", "tray.png"):  # macOS swaps in its own icon.png, so the tray keeps its own file
        app[256].save(a / name)
    app[256].save(root / "android/app/src/main/res/drawable-nodpi/title_printer.png")
    for n in (48, 64, 128, 256):
        app[n].save(root / f"app/packaging/linux/icons/tailprint-time-{n}.png")
    white = render(silhouette, ANDROID.values())
    for density, n in ANDROID.items():
        white[n].save(root / f"android/app/src/main/res/drawable-{density}/ic_stat_tailprint.png")

main(pathlib.Path(__file__).resolve().parents[3])
