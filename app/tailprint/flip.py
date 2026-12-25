"""Two-sided printing by hand, for printers that can't turn the paper themselves (Epson L310 and friends).
The job is split into two PDFs: the fronts, printed now, and the backs, printed once the sender has turned
the stack over and pressed Continue."""
from dataclasses import replace
from pathlib import Path

from . import printing

# what a page count can be read from; anything else (a picture) is one sheet anyway
CAN_SPLIT = {".pdf", ".txt"} | printing.OFFICE_EXT


def _to_pdf(src: Path, tmp: Path, opts) -> Path:
    ext = src.suffix.lower()
    if ext in printing.TEXT_EXT:
        return printing._text_to_pdf(src, tmp, opts)
    if ext in printing.OFFICE_EXT:
        return printing._office_to_pdf(src, tmp)
    return src


def _wanted(spec: str, count: int) -> list:
    """Page indexes for a range such as "1-3,5"; all of them if it is empty."""
    spec = spec.replace(" ", "")
    if not spec:
        return list(range(count))
    if not printing._PAGES_RE.fullmatch(spec):
        raise printing.PrintError("Bad page range (use e.g. 1-3,5)")
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        first, last = int(a), int(b or a)
        out += [n - 1 for n in range(max(1, first), min(count, last) + 1)]
    if not out:
        raise printing.PrintError(f"The file only has {count} page(s)")
    return out


def _write(doc, pages: list, path: Path):
    """`pages`: page indexes of `doc`; None is a blank page the size of the page before it."""
    import pypdfium2 as pdfium
    out = pdfium.PdfDocument.new()
    size = doc[0].get_size()
    for index in pages:
        if index is None:
            out.new_page(*size)
        else:
            out.import_pages(doc, [index])
            size = doc[index].get_size()
    out.save(str(path))
    out.close()


def split(src: Path, tmp: Path, opts, job_id: str, reverse: bool = False):
    """-> (front.pdf, back.pdf, options for both, sheets, edge to turn on), or None if there is nothing to turn over.
    The paper saver, when asked for, runs first: it is its finished sides that are split.
    `reverse`: for printers whose stack comes out the other way round, the backs go last sheet first."""
    if src.suffix.lower() not in CAN_SPLIT:
        return None
    pdf = _to_pdf(src, tmp, opts)
    if opts.nup > 1 or opts.skip_blank:
        pdf, opts = printing._save_paper(pdf, tmp, opts, opts)    # `edge` may change: see papersaver
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(str(pdf))
    except pdfium.PdfiumError:
        raise printing.PrintError("Couldn't read the pages of this PDF (is it password protected?)")
    try:
        pages = _wanted(opts.pages, len(doc))
        if len(pages) < 2:
            return None
        fronts, backs = pages[0::2], pages[1::2]
        backs += [None] * (len(fronts) - len(backs))       # the last sheet may have an empty back
        if reverse:
            backs = backs[::-1]
        copies = max(1, min(int(opts.copies), 99))
        front, back = tmp / f"tp-{job_id}-front.pdf", tmp / f"tp-{job_id}-back.pdf"
        _write(doc, fronts * copies, front)
        _write(doc, backs * copies, back)
    finally:
        doc.close()
    one = replace(opts, copies=1, pages="", duplex="one", by_hand=False)
    return front, back, one, len(fronts) * copies, opts.duplex


def instructions(edge: str, reverse: bool = False) -> str:
    """What to do with the stack between the two sides."""
    end = ("other end of the paper going in first this time" if edge == "short"
           else "same end of the paper going in first as the first time")
    text = ("Turn the whole printed stack over, like the page of a book, and put it back in the paper tray "
            f"with the blank side ready to print and the {end}. ")
    if not reverse:
        text += "Keep the sheets in the order they are in. "
    return text + "Then press Continue."
