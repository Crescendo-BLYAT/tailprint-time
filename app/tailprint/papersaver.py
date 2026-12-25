"""Paper saver: several pages on one sheet, and blank pages left out.

It runs before the printing engine and hands on a finished PDF, one page per printed side, so copies,
two-sided and paper size keep working on the result. Pictures aren't touched: only documents."""
from pathlib import Path

from . import papers

PER_SHEET = (1, 2, 4)
GAP = 4 * 72 / 25.4        # points around and between the pages on a shared sheet
CHECK_DPI = 150


class Problem(ValueError):
    pass


def sheets(pages: int, duplex: str) -> int:
    return (pages + 1) // 2 if duplex else pages


def pick(pages: str, count: int) -> list:
    """"1-3,5" -> page indexes from 0, leaving out pages the document doesn't have. "" means all."""
    if not pages:
        return list(range(count))
    found = []
    for part in pages.split(","):
        lo, _, hi = part.partition("-")
        lo, hi = sorted((int(lo), int(hi or lo)))
        found += range(max(lo, 1) - 1, min(hi, count))
    return found


def is_blank(page) -> bool:
    """True only if printing the page would leave the sheet untouched: any pixel that isn't pure white,
    however faint, keeps it."""
    import pypdfium2.raw as pdfium_c

    if pdfium_c.FPDFPage_CountObjects(page) == 0 and pdfium_c.FPDFPage_GetAnnotCount(page) == 0:
        return True
    width, height = page.get_size()
    scale = min(CHECK_DPI / 72, 3000 / max(width, height))
    image = page.render(scale=scale, may_draw_forms=True, optimize_mode="print").to_pil().convert("RGB")
    return all(low == 255 for low, _ in image.getextrema())


def _sheet_size(paper: str, first_page) -> tuple:
    """(width, height) in points, upright: the chosen paper, or else the document's own."""
    mm = papers.size_of(paper) if paper else None
    size = tuple(v * 72 / 25.4 for v in mm) if mm else first_page
    return tuple(sorted(size))


def _place(box, cell, turned, sheet_height):
    """The matrix (a, b, c, d, e, f) that fits a page of size `box` into `cell` (x, y, w, h) of the sheet
    as it's read. A sheet read sideways is turned onto the upright paper."""
    x, y, w, h = cell
    scale = min(w / box[0], h / box[1])
    left = x + (w - box[0] * scale) / 2
    bottom = y + (h - box[1] * scale) / 2
    if not turned:
        return scale, 0, 0, scale, left, bottom
    return 0, -scale, scale, 0, bottom, sheet_height - left


def _impose(src, keep, per_sheet, paper):
    """A new document with `per_sheet` of the kept pages on each sheet -> (document, read sideways?)."""
    import pypdfium2 as pdfium

    sizes = [src[i].get_size() for i in keep]
    wide_pages = sum(w > h for w, h in sizes) * 2 > len(sizes)
    paper_w, paper_h = _sheet_size(paper, sizes[0])
    cols, rows = (2, 2) if per_sheet == 4 else (1, 2) if wide_pages else (2, 1)
    # two upright pages side by side, or four wide ones, read best on a sheet held sideways
    turned = wide_pages == (per_sheet == 4)
    read_w, read_h = (paper_h, paper_w) if turned else (paper_w, paper_h)
    cell_w = (read_w - GAP * (cols + 1)) / cols
    cell_h = (read_h - GAP * (rows + 1)) / rows

    out = pdfium.PdfDocument.new()
    for start in range(0, len(keep), per_sheet):
        sheet = out.new_page(paper_w, paper_h)
        for slot, index in enumerate(keep[start:start + per_sheet]):
            col, row = slot % cols, slot // cols
            cell = (GAP + col * (cell_w + GAP), read_h - (row + 1) * (cell_h + GAP), cell_w, cell_h)
            form = src.page_as_xobject(index, out)
            placed = form.as_pageobject()
            box = sizes[start + slot]
            matrix = _place(box, cell, turned, paper_h)
            placed.transform(pdfium.PdfMatrix(*matrix))
            sheet.insert_obj(placed)
        sheet.gen_content()
    return out, turned


def prepare(source: Path, out: Path, *, per_sheet=1, skip_blank=False, pages="", paper="", duplex=""):
    """Writes the pages to print to `out`. Returns (duplex to print them with, sides before, sides after)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    try:
        src = pdfium.PdfDocument(source)
        src.init_forms()  # filled-in fields are part of the page
        count = len(src)
    except pdfium.PdfiumError:
        raise Problem("Paper saver can't open this PDF (is it password protected or damaged?)")
    try:
        chosen = pick(pages, count)
        if not chosen:
            raise Problem(f"The document has no pages {pages}" if pages else "The document has no pages")
        keep = chosen
        if skip_blank:
            blank = {i: is_blank(src[i]) for i in set(chosen)}
            keep = [i for i in chosen if not blank[i]]
            if not keep:
                raise Problem("Every page is blank, so nothing was printed")
        # Notes and form fields live beside the page, and neither way of building the new document takes
        # the form along: draw them onto the page, or they'd be left behind.
        for i in set(keep):
            # not page.flatten(): it refuses a PDF that has no form, even one with notes to keep
            if pdfium_c.FPDFPage_Flatten(src[i], pdfium_c.FLAT_PRINT) == pdfium_c.FLATTEN_FAIL:
                raise Problem("Paper saver couldn't draw this PDF's notes onto the page")
        if per_sheet > 1:
            result, turned = _impose(src, keep, per_sheet, paper)
            if turned and duplex:
                # "long edge" means turning the sheet like a book page, as it's read
                duplex = {"long": "short", "short": "long"}[duplex]
        else:
            result = pdfium.PdfDocument.new()
            result.import_pages(src, keep)
        result.save(out)
        sides = len(result)
        result.close()
        return duplex, len(chosen), sides
    except pdfium.PdfiumError as e:
        raise Problem(f"Paper saver couldn't lay out this PDF: {e}")
    finally:
        src.close()
