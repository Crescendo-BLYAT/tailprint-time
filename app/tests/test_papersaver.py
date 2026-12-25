import pytest
from PIL import Image

from tailprint import papersaver, papers, printing

pdfium = pytest.importorskip("pypdfium2")
MM = 72 / 25.4


def make_pdf(path, pages):
    """pages: None for a blank page, else the grey (0 black .. 254 almost white) of a block on it."""
    images = []
    for grey in pages:
        image = Image.new("L", (595, 842), 255)
        if grey is not None:
            image.paste(grey, (100, 100, 200, 130))
        images.append(image)
    # lossless: JPEG would turn the faint greys into something else
    images[0].convert("1" if all(g in (None, 0) for g in pages) else "P").save(
        path, "PDF", resolution=72, save_all=True,
        append_images=[i.convert("1" if all(g in (None, 0) for g in pages) else "P") for i in images[1:]])
    return path


def sizes(path):
    doc = pdfium.PdfDocument(path)
    out = [tuple(round(v / MM) for v in doc[i].get_size()) for i in range(len(doc))]
    doc.close()
    return out


def inked(path, page):
    """Where the page has ink, as fractions of its width and height (from the top left)."""
    doc = pdfium.PdfDocument(path)
    image = doc[page].render(scale=1).to_pil().convert("L")
    doc.close()
    box = image.point(lambda v: 255 if v < 255 else 0).getbbox()
    return box and (box[0] / image.width, box[1] / image.height, box[2] / image.width, box[3] / image.height)


def test_page_ranges():
    assert papersaver.pick("", 3) == [0, 1, 2]
    assert papersaver.pick("2-3,1,9", 4) == [1, 2, 0]


def test_blank_pages_are_skipped_but_faint_ones_are_not(tmp_path):
    src = make_pdf(tmp_path / "a.pdf", [0, None, 254, None])
    duplex, before, after = papersaver.prepare(src, tmp_path / "out.pdf", skip_blank=True, duplex="long")
    assert (duplex, before, after) == ("long", 4, 2)
    assert inked(tmp_path / "out.pdf", 1)


def test_all_blank_prints_nothing(tmp_path):
    with pytest.raises(papersaver.Problem):
        papersaver.prepare(make_pdf(tmp_path / "a.pdf", [None, None]), tmp_path / "out.pdf", skip_blank=True)


@pytest.mark.parametrize("per_sheet,sheets,duplex", [(2, 3, "short"), (4, 2, "long")])
def test_pages_share_a_sheet(tmp_path, per_sheet, sheets, duplex):
    src = make_pdf(tmp_path / "a.pdf", [0] * 5)
    result = papersaver.prepare(src, tmp_path / "out.pdf", per_sheet=per_sheet, paper="a4", duplex="long")
    assert result == (duplex, 5, sheets)  # a sheet read sideways flips on the other edge
    assert sizes(tmp_path / "out.pdf") == [(210, 297)] * sheets


def test_reading_order_of_two_and_four_up(tmp_path):
    src = make_pdf(tmp_path / "a.pdf", [0, 0])
    one = make_pdf(tmp_path / "b.pdf", [0])
    # 2-up: the sheet is turned, so page 1 is in the top half of the upright paper
    papersaver.prepare(one, tmp_path / "two.pdf", per_sheet=2, paper="a4")
    assert inked(tmp_path / "two.pdf", 0)[3] < 0.5
    papersaver.prepare(src, tmp_path / "four.pdf", per_sheet=4, paper="a4")
    left, top, right, bottom = inked(tmp_path / "four.pdf", 0)
    assert top < 0.25 and bottom < 0.25 and left < 0.3 and right > 0.5  # page 1 left, page 2 right, top row


def test_the_printer_gets_the_laid_out_pdf(tmp_path, monkeypatch):
    sent = []

    def fake_run(cmd, **kw):
        path = next(c for c in cmd[1:] if str(c).endswith(".pdf"))
        sent.append((cmd, sizes(path)))

    monkeypatch.setattr(printing, "run", fake_run)
    monkeypatch.setattr(printing, "sumatra_path", lambda: "sumatra")
    monkeypatch.setattr(printing.shutil, "which", lambda name: name)
    monkeypatch.setattr(papers, "resolve", lambda printer, paper: ("", ""))
    src = make_pdf(tmp_path / "a.pdf", [0, None, 0, 0, 0])
    opts = printing.Options(printer="L310", copies=2, nup=2, skip_blank=True, pages="1-5", paper="a4")
    printing.print_file(src, opts)
    assert opts.saved == 6  # 5 sheets each without it, 2 with it, twice
    assert sent[0][1] == [(210, 297)] * 2 and "1-5" not in " ".join(map(str, sent[0][0]))


def test_nothing_changes_unless_asked(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(printing, "run", lambda cmd, **kw: sent.append(cmd))
    monkeypatch.setattr(printing, "sumatra_path", lambda: "sumatra")
    monkeypatch.setattr(printing.shutil, "which", lambda name: name)
    monkeypatch.setattr(papersaver, "prepare", lambda *a, **kw: pytest.fail("the paper saver ran"))
    src = make_pdf(tmp_path / "a.pdf", [0, None])
    printing.print_file(src, printing.Options(printer="L310"))
    assert str(src) in map(str, sent[0])


def make_annotated(path, subtype, form):
    """One page whose only ink is an annotation: a black box, as a note or as a filled form field."""
    box = b"0 g 0 0 200 100 re f"
    objects = [
        b"<</Type/Catalog/Pages 2 0 R%s>>" % (b"/AcroForm<</Fields[4 0 R]>>" if form else b""),
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Annots[4 0 R]>>",
        b"<</Type/Annot/Subtype/%s/FT/Tx/T(a)/F 4/Rect[100 600 300 700]/AP<</N 5 0 R>>>>" % subtype,
        b"<</Type/XObject/Subtype/Form/BBox[0 0 200 100]/Length %d>>stream\n%s\nendstream" % (len(box), box),
    ]
    out, offsets = bytearray(b"%PDF-1.6\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % xref
    path.write_bytes(bytes(out))
    return path


@pytest.mark.parametrize("subtype,form", [(b"Stamp", False), (b"Widget", True)])
@pytest.mark.parametrize("how", [dict(per_sheet=2), dict(per_sheet=4), dict(skip_blank=True), dict(pages="1")])
def test_notes_and_filled_fields_stay_on_the_page(tmp_path, subtype, form, how):
    src = make_annotated(tmp_path / "a.pdf", subtype, form)
    papersaver.prepare(src, tmp_path / "out.pdf", **how)
    assert inked(tmp_path / "out.pdf", 0)  # inked() renders without the form, as a plain viewer would
