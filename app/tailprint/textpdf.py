"""Plain text -> PDF, so .txt files get copies, pages, two-sided and paper size like any other file.
(Notepad's command line printing on Windows ignores all of them.)"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DPI = 150
MAX_PAGES = 200
SIZES_MM = {"a3": (297, 420), "a4": (210, 297), "a5": (148, 210), "a6": (105, 148), "letter": (216, 279),
            "legal": (216, 356), "tabloid": (279, 432), "statement": (140, 216)}
FONTS = ("consola.ttf", "cour.ttf", "DejaVuSansMono.ttf")
WIDE_FONTS = ("msyh.ttc", "msgothic.ttc", "malgun.ttf", "NotoSansCJK-Regular.ttc")  # Chinese, Japanese, Korean


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _font(text: str, size: int):
    names = (WIDE_FONTS + FONTS) if any("\u2e80" <= c <= "\uffef" for c in text) else FONTS
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _wrap(line: str, font, width: int) -> list:
    out = []
    while font.getlength(line) > width:
        lo, hi = 1, len(line)
        while lo < hi:  # longest start of the line that fits
            mid = (lo + hi + 1) // 2
            if font.getlength(line[:mid]) <= width:
                lo = mid
            else:
                hi = mid - 1
        space = line.rfind(" ", 0, lo + 1)
        cut = space if space > lo // 2 else lo
        out.append(line[:cut])
        line = line[cut:].lstrip(" ")
    out.append(line)
    return out


def make_pdf(src: Path, out: Path, paper: str = "", orientation: str = ""):
    """Raises ValueError if the text would be more than MAX_PAGES pages."""
    text = decode(src.read_bytes()).replace("\r\n", "\n").replace("\r", "\n")
    w, h = (round(mm / 25.4 * DPI) for mm in SIZES_MM.get(paper.lower(), SIZES_MM["a4"]))
    if orientation == "landscape":
        w, h = h, w
    margin, size = round(0.6 * DPI), round(10 / 72 * DPI)  # 15 mm, 10 pt
    font, step = _font(text, size), round(size * 1.3)
    per_page = max(1, (h - 2 * margin) // step)

    pages = [[]]
    for i, chunk in enumerate(text.rstrip("\n").split("\f")):  # form feed = new page
        if i:
            pages.append([])
        for line in chunk.split("\n"):
            for part in _wrap(line.expandtabs(8), font, w - 2 * margin):
                if len(pages[-1]) == per_page:
                    pages.append([])
                pages[-1].append(part)
            if len(pages) > MAX_PAGES:
                raise ValueError(f"That text file is longer than {MAX_PAGES} pages")

    images = []
    for lines in pages:
        img = Image.new("L", (w, h), 255)
        draw = ImageDraw.Draw(img)
        for n, line in enumerate(lines):
            draw.text((margin, margin + n * step), line, font=font, fill=0)
        images.append(img)
    images[0].save(out, "PDF", resolution=DPI, save_all=True, append_images=images[1:])
