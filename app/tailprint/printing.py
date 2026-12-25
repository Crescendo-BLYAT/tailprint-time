"""Turns an uploaded file into a print job.
Windows: through the Windows spooler (SumatraPDF engine). Linux/Pi: through CUPS (`lp`).
Either way it works with every printer brand that has a driver, and driver features
(duplex, colour, paper size) are passed through where the printer supports them."""
import datetime
import os
import platform
import re
import shutil
import tempfile
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import papers, papersaver
from .paths import bundle_dir
from .util import IS_MAC, IS_WIN, run

DIRECT_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".xps"}
IMAGE_CONVERT_EXT = {".webp"}
OFFICE_EXT = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf"}
TEXT_EXT = {".txt"}
if not IS_WIN:
    DIRECT_EXT = DIRECT_EXT - {".xps"}
SUPPORTED = DIRECT_EXT | IMAGE_CONVERT_EXT | OFFICE_EXT | TEXT_EXT
_PAGES_RE = re.compile(r"\d+(-\d+)?(,\d+(-\d+)?)*")
_lock = threading.Lock()  # one job at a time keeps drivers and Office happy


class PrintError(Exception):
    pass


@dataclass
class Options:
    printer: str = ""
    copies: int = 1
    duplex: str = ""        # "", "long", "short"
    mono: bool = False
    paper: str = ""
    pages: str = ""
    orientation: str = ""   # "", "portrait", "landscape"
    scale: str = "fit"      # fit | shrink | none
    by_hand: bool = False   # two-sided by turning the stack over (see flip.py)
    spooled: list = field(default_factory=list)   # CUPS request ids of what was sent
    nup: int = 1            # paper saver: 1, 2 or 4 pages on a sheet
    skip_blank: bool = False
    saved: int = 0          # set by print_file: sheets of paper the paper saver spared

    def sumatra_settings(self, paper: str = "") -> str:
        """`paper`: the option papers.resolve() gave for this printer."""
        parts = []
        pages = re.sub(r"\s+", "", self.pages)
        if pages:
            if not _PAGES_RE.fullmatch(pages):
                raise PrintError("Bad page range (use e.g. 1-3,5)")
            parts.append(pages)
        parts.append({"fit": "fit", "shrink": "shrink", "none": "noscale"}.get(self.scale, "fit"))
        parts.append(f"{max(1, min(int(self.copies), 99))}x")
        if self.duplex == "long":
            parts.append("duplexlong")
        elif self.duplex == "short":
            parts.append("duplexshort")
        elif self.duplex == "one":      # one pass of two-sided by hand: whatever the driver's default is
            parts.append("simplex")
        if self.mono:
            parts.append("monochrome")
        if paper:
            parts.append(paper)
        if self.orientation in ("portrait", "landscape"):
            parts.append(self.orientation)
        return ",".join(parts)


    def lp_args(self, paper: str = "") -> list:
        """CUPS `lp -o ...` equivalents of the options."""
        a = []
        pages = re.sub(r"\s+", "", self.pages)
        if pages:
            if not _PAGES_RE.fullmatch(pages):
                raise PrintError("Bad page range (use e.g. 1-3,5)")
            a += ["-o", f"page-ranges={pages}"]
        a += {"fit": ["-o", "fit-to-page"], "shrink": ["-o", "print-scaling=auto"],
              "none": ["-o", "print-scaling=none"]}.get(self.scale, ["-o", "fit-to-page"])
        if self.duplex in ("long", "short"):
            a += ["-o", f"sides=two-sided-{self.duplex}-edge"]
        elif self.duplex == "one":
            a += ["-o", "sides=one-sided"]
        if self.mono:
            a += ["-o", "print-color-mode=monochrome"]
        if paper:
            a += ["-o", paper]
        if self.orientation == "portrait":
            a += ["-o", "orientation-requested=3"]
        elif self.orientation == "landscape":
            a += ["-o", "orientation-requested=4"]
        return a


# ---------- tools ----------
def _first_existing(paths):
    for p in paths:
        if p and Path(p).exists():
            return str(p)
    return None


def sumatra_path():
    env = os.environ
    return (_first_existing([
        bundle_dir() / "vendor" / "SumatraPDF.exe",
        Path(env.get("LOCALAPPDATA", "")) / "SumatraPDF" / "SumatraPDF.exe",
        Path(env.get("ProgramFiles", "")) / "SumatraPDF" / "SumatraPDF.exe",
        Path(env.get("ProgramFiles(x86)", "")) / "SumatraPDF" / "SumatraPDF.exe",
    ]) or shutil.which("SumatraPDF"))


def soffice_path():
    env = os.environ
    return (shutil.which("soffice") or _first_existing([
        Path(env.get("ProgramFiles", "")) / "LibreOffice" / "program" / "soffice.exe",
        Path(env.get("ProgramFiles(x86)", "")) / "LibreOffice" / "program" / "soffice.exe",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]))


# ---------- conversions ----------
def _libreoffice_to_pdf(src: Path, tmp: Path) -> Path:
    exe = soffice_path()
    if not exe:
        raise PrintError("no LibreOffice")
    profile = (tmp / "lo-profile").as_uri()
    run([exe, "--headless", "--norestore", f"-env:UserInstallation={profile}",
         "--convert-to", "pdf", "--outdir", str(tmp), str(src)], timeout=240)
    pdf = tmp / (src.stem + ".pdf")
    if not pdf.exists():
        raise PrintError("LibreOffice couldn't convert the file")
    return pdf


def _msoffice_to_pdf(src: Path, tmp: Path) -> Path:
    try:
        import pythoncom
        import win32com.client as wc
    except ImportError:
        raise PrintError("no Office")
    out = tmp / (src.stem + ".pdf")
    ext = src.suffix.lower()
    pythoncom.CoInitialize()
    try:
        if ext in (".doc", ".docx", ".rtf", ".odt"):
            app = wc.DispatchEx("Word.Application")
            app.Visible = False
            try:
                doc = app.Documents.Open(str(src), ReadOnly=True)
                doc.ExportAsFixedFormat(str(out), 17)
                doc.Close(False)
            finally:
                app.Quit()
        elif ext in (".xls", ".xlsx", ".ods"):
            app = wc.DispatchEx("Excel.Application")
            app.Visible = False
            app.DisplayAlerts = False
            try:
                wb = app.Workbooks.Open(str(src), ReadOnly=True)
                wb.ExportAsFixedFormat(0, str(out))
                wb.Close(False)
            finally:
                app.Quit()
        elif ext in (".ppt", ".pptx", ".odp"):
            app = wc.DispatchEx("PowerPoint.Application")
            try:
                pres = app.Presentations.Open(str(src), WithWindow=False)
                pres.SaveAs(str(out), 32)
                pres.Close()
            finally:
                app.Quit()
    except PrintError:
        raise
    except Exception as e:
        raise PrintError(f"Microsoft Office couldn't convert the file: {e}")
    finally:
        pythoncom.CoUninitialize()
    if not out.exists():
        raise PrintError("Microsoft Office couldn't convert the file")
    return out


def _office_to_pdf(src: Path, tmp: Path) -> Path:
    if not IS_WIN:
        try:
            return _libreoffice_to_pdf(src, tmp)
        except PrintError as e:
            if str(e) == "no LibreOffice":
                if IS_MAC:
                    raise PrintError("To print Word/Excel/PowerPoint files, install LibreOffice on the server Mac")
                raise PrintError("To print Word/Excel/PowerPoint files, install LibreOffice on the server "
                                 "(sudo apt install libreoffice-writer libreoffice-calc libreoffice-impress)")
            raise
    try:
        return _libreoffice_to_pdf(src, tmp)
    except PrintError as e:
        if str(e) != "no LibreOffice":
            raise
    try:
        return _msoffice_to_pdf(src, tmp)
    except PrintError as e:
        if str(e) != "no Office":
            raise
    raise PrintError("To print Word/Excel/PowerPoint files, install LibreOffice (free) or Microsoft Office on this PC")


def _text_to_pdf(src: Path, tmp: Path, opts: Options) -> Path:
    from . import textpdf
    out = tmp / (src.stem + ".pdf")
    try:
        textpdf.make_pdf(src, out, opts.paper, opts.orientation)
    except ValueError as e:
        raise PrintError(str(e))
    return out


def _to_png(src: Path, tmp: Path) -> Path:
    from PIL import Image
    out = tmp / (src.stem + ".png")
    Image.open(src).convert("RGB").save(out)
    return out


# ---------- paper saver ----------
def _save_paper(work: Path, tmp: Path, opts: Options, asked: Options):
    """-> (PDF with the pages laid out, the options to print it with). Reports back through asked.saved."""
    pages = re.sub(r"\s+", "", opts.pages)
    if pages and not _PAGES_RE.fullmatch(pages):
        raise PrintError("Bad page range (use e.g. 1-3,5)")
    out = tmp / f"{work.stem}-sheets.pdf"
    try:
        duplex, before, after = papersaver.prepare(work, out, per_sheet=opts.nup, skip_blank=opts.skip_blank,
                                                   pages=pages, paper=opts.paper, duplex=opts.duplex)
    except papersaver.Problem as e:
        raise PrintError(str(e))
    copies = max(1, min(int(opts.copies), 99))
    asked.saved = max(0, papersaver.sheets(before, opts.duplex) - papersaver.sheets(after, opts.duplex)) * copies
    ready = replace(opts, pages="", duplex=duplex, nup=1, skip_blank=False)
    if opts.nup > 1:
        ready.orientation = ""  # the sheets are already laid out
    return out, ready


# ---------- main entry ----------
def print_file(src: Path, opts: Options) -> str:
    """Returns a note for the sender, or "" if the job went out as asked."""
    if not opts.printer:
        raise PrintError("No printer selected")
    ext = src.suffix.lower()
    if ext not in SUPPORTED:
        raise PrintError(f"Can't print '{ext}' files")
    asked = opts  # the caller's own object: the sheets saved are written back to it
    paper, note = papers.resolve(opts.printer, opts.paper)
    if note and opts.scale == "none":
        opts = replace(opts, scale="shrink")  # full size would cut the page off
    saving = (opts.nup > 1 or opts.skip_blank) and (ext == ".pdf" or ext in OFFICE_EXT | TEXT_EXT)
    with _lock, tempfile.TemporaryDirectory(prefix="tailprint_") as t:
        tmp = Path(t)
        work = src
        if ext in OFFICE_EXT:
            work = _office_to_pdf(src, tmp)
        elif ext in TEXT_EXT and (IS_WIN or saving):  # CUPS takes plain text as it is
            work = _text_to_pdf(src, tmp, opts)
        elif ext in IMAGE_CONVERT_EXT:
            work = _to_png(src, tmp)
        if saving:
            work, opts = _save_paper(work, tmp, opts, asked)
        if not IS_WIN:
            if not shutil.which("lp"):
                raise PrintError("CUPS isn't available on the server (Linux: sudo apt install cups)")
            said = run(["lp", "-d", opts.printer, "-n", str(max(1, min(int(opts.copies), 99))), *opts.lp_args(paper),
                        str(work)], timeout=120)
            asked.spooled += re.findall(r"request id is (\S+)", said or "")
            return note
        exe = sumatra_path()
        if not exe:
            raise PrintError("Print engine (SumatraPDF) is missing: reinstall TailPrint")
        run([exe, "-print-to", opts.printer, "-print-settings", opts.sumatra_settings(paper), "-silent",
             "-exit-when-done", str(work)], timeout=300)
        return note


def print_test_page(printer: str):
    from . import testpage
    out = Path(tempfile.gettempdir()) / "tailprint_test.png"
    testpage.make_png(printer, out)
    print_file(out, Options(printer=printer))
