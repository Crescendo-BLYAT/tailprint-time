"""Paper sizes. A job can name a size ("a3") or give its measurements ("210x330mm"); both are
matched by measurements against what the printer's driver offers, whatever the driver calls it."""
import re
from pathlib import Path

from .util import IS_WIN, run

# The sizes Word, Google Docs, LibreOffice and OpenOffice offer, the usual ones first. The menus in the web page
# and the Android and iOS apps and the Linux PPD repeat this list; tests/test_papers.py keeps them the same.
# (name, label, width mm, height mm, PPD keyword)
PAPERS = [
    ("a4", "A4", 210, 297, "A4"),
    ("letter", "Letter", 215.9, 279.4, "Letter"),
    ("legal", "Legal", 215.9, 355.6, "Legal"),
    ("f4", "F4", 210, 330, "F4"),
    ("a3", "A3", 297, 420, "A3"),
    ("a5", "A5", 148, 210, "A5"),
    ("folio", "Folio (8.5×13 in)", 215.9, 330.2, "Folio"),
    ("a6", "A6", 105, 148, "A6"),
    ("b4", "B4", 250, 353, "ISOB4"),
    ("b5", "B5", 176, 250, "ISOB5"),
    ("b6", "B6", 125, 176, "ISOB6"),
    ("jis-b4", "B4 (JIS)", 257, 364, "B4"),
    ("jis-b5", "B5 (JIS)", 182, 257, "B5"),
    ("jis-b6", "B6 (JIS)", 128, 182, "B6"),
    ("executive", "Executive", 184.15, 266.7, "Executive"),
    ("statement", "Statement", 139.7, 215.9, "Statement"),
    ("tabloid", "Tabloid", 279.4, 431.8, "Tabloid"),
    ("quarto", "Quarto", 215, 275, "Quarto"),
    ("16k", "16K", 184, 260, "16K"),
    ("32k", "32K", 130, 184, "32K"),
    ("big-32k", "Big 32K", 140, 203, "Big32K"),
    ("4x6", "4×6 in", 101.6, 152.4, "w288h432"),
    ("5x7", "5×7 in", 127, 177.8, "w360h504"),
    ("postcard", "Japanese postcard", 100, 148, "Postcard"),
    ("env-dl", "Envelope DL", 110, 220, "EnvDL"),
    ("env-c4", "Envelope C4", 229, 324, "EnvC4"),
    ("env-c5", "Envelope C5", 162, 229, "EnvC5"),
    ("env-c6", "Envelope C6", 114, 162, "EnvC6"),
    ("env-c65", "Envelope C6/5", 114, 229, "EnvC65"),
    ("env-6", "Envelope #6¾", 92.08, 165.1, "EnvPersonal"),
    ("env-monarch", "Envelope Monarch", 98.43, 190.5, "EnvMonarch"),
    ("env-9", "Envelope #9", 98.43, 225.43, "Env9"),
    ("env-10", "Envelope #10", 104.78, 241.3, "Env10"),
    ("env-11", "Envelope #11", 114.3, 263.53, "Env11"),
    ("env-12", "Envelope #12", 120.65, 279.4, "Env12"),
]
SIZES_MM = {name: (w, h) for name, _, w, h, _ in PAPERS}
LABELS = {name: text for name, text, *_ in PAPERS}
TOLERANCE_MM = 3
_CUSTOM = re.compile(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)mm")
_MEDIABOX = re.compile(rb"/MediaBox\s*\[\s*" + rb"\s+".join([rb"(-?\d*\.?\d+)"] * 4) + rb"\s*\]")


def size_of(paper: str):
    """(width, height) in mm, portrait way round, or None if `paper` isn't a size."""
    paper = paper.strip().lower()
    size = SIZES_MM.get(paper)
    m = _CUSTOM.fullmatch(paper)
    if m:
        size = (float(m[1]), float(m[2]))
    if not size or not all(20 <= side <= 2000 for side in size):
        return None
    return tuple(sorted(size))


def label(paper: str) -> str:
    paper = paper.strip().lower()
    if paper in LABELS:
        return LABELS[paper]
    w, h = size_of(paper)
    return f"{w:g}×{h:g} mm"


def _off(a, b) -> float:
    return max(abs(x - y) for x, y in zip(sorted(a), sorted(b)))


def name_for(size) -> str:
    """The name of a size, or its measurements if it has none."""
    best = min(SIZES_MM, key=lambda n: _off(SIZES_MM[n], size))
    if _off(SIZES_MM[best], size) <= TOLERANCE_MM:
        return best
    w, h = sorted(size)
    return f"{w:.0f}x{h:.0f}mm"


def closest(size, offered):
    """offered: [(key, (width, height) in mm)]. The key of the matching size, or None."""
    fits = [(_off(mm, size), i) for i, (_, mm) in enumerate(offered) if _off(mm, size) <= TOLERANCE_MM]
    return offered[min(fits)[1]][0] if fits else None


def from_pdf(path) -> str:
    """The first page's size in a PDF made by a print dialog, or "" if it can't be read."""
    try:
        with Path(path).open("rb") as f:
            m = _MEDIABOX.search(f.read(20_000_000))
        x0, y0, x1, y1 = (float(v) for v in m.groups())
    except (OSError, AttributeError, ValueError):
        return ""
    name = name_for((abs(x1 - x0) * 25.4 / 72, abs(y1 - y0) * 25.4 / 72))
    return name if size_of(name) else ""


# ---------- what the printer offers ----------
def windows_sizes(printer: str) -> list:
    """[(DMPAPER id, (width, height) in mm)] from the driver."""
    import ctypes
    from ctypes import wintypes

    ask = ctypes.WinDLL("winspool.drv").DeviceCapabilitiesW
    ask.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.WORD, ctypes.c_void_p, ctypes.c_void_p]
    ask.restype = ctypes.c_int
    dc_papers, dc_papersize = 2, 3
    n = ask(printer, None, dc_papers, None, None)
    if n <= 0 or ask(printer, None, dc_papersize, None, None) != n:
        return []
    ids, sizes = (wintypes.WORD * n)(), (wintypes.POINT * n)()  # sizes are in tenths of a mm
    ask(printer, None, dc_papers, ids, None)
    ask(printer, None, dc_papersize, sizes, None)
    return [(ids[i], (sizes[i].x / 10, sizes[i].y / 10)) for i in range(n)]


# CUPS names that don't carry their own measurements (in PPD files "B5" means the JIS size)
_CUPS_NAMES = {**{name: name for name in SIZES_MM}, **{ppd.lower(): name for name, *_, ppd in PAPERS},
               "ledger": "tabloid"}


def _cups_size(name: str):
    n = name.lower()
    m = re.fullmatch(r"w(\d+)h(\d+)", n)  # points
    if m:
        return int(m[1]) * 25.4 / 72, int(m[2]) * 25.4 / 72
    m = re.search(r"_(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(mm|in)$", n)  # iso_a4_210x297mm
    if m:
        k = 25.4 if m[3] == "in" else 1
        return float(m[1]) * k, float(m[2]) * k
    known = _CUPS_NAMES.get(n)
    return SIZES_MM[known] if known else None


def cups_sizes(listing: str):
    """Reads `lpoptions -p NAME -l`. Returns ([(name, size in mm)], takes custom sizes)."""
    for line in listing.splitlines():
        if line.startswith("PageSize/") or line.startswith("PageSize:"):
            names = [t.lstrip("*") for t in line.split(":", 1)[1].split()]
            offered = [(n, _cups_size(n)) for n in names]
            return [(n, s) for n, s in offered if s], any(n.startswith("Custom.") for n in names)
    return [], False


def resolve(printer: str, paper: str):
    """How to ask `printer` for `paper`: (option, warning). The option is SumatraPDF's on Windows and
    lp's elsewhere; "" leaves the printer's own default."""
    size = size_of(paper)
    if not size:
        return "", ""
    named = paper.strip().lower() in SIZES_MM
    try:
        if IS_WIN:
            offered, custom = windows_sizes(printer), False
        else:
            offered, custom = cups_sizes(run(["lpoptions", "-p", printer, "-l"], timeout=15))
    except Exception:
        offered, custom = [], False
    found = closest(size, offered)
    if found is not None:
        return (f"paperkind={found}" if IS_WIN else f"media={found}"), ""
    mm = f"media=Custom.{size[0]:g}x{size[1]:g}mm"
    if custom:
        return mm, ""
    if not offered:  # the printer didn't say what it takes: pass the wish on
        if IS_WIN:
            return (f"paper={paper.strip().lower()}" if named else ""), ""
        ppd = {name: ppd for name, *_, ppd in PAPERS}
        return f"media={ppd[paper.strip().lower()] if named else mm[6:]}", ""
    return "", (f"{printer} has no {label(paper)} paper, so it uses its default paper size, "
                "with the page scaled to fit.")
