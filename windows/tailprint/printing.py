"""Turns an uploaded file into a print job. Printing goes through the Windows spooler (SumatraPDF engine),
so it works with every printer brand that has a Windows driver, and driver features
(duplex, colour, paper size) are passed through where the printer supports them."""
import datetime
import os
import platform
import re
import shutil
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from .paths import bundle_dir
from .util import run

DIRECT_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".xps"}
IMAGE_CONVERT_EXT = {".webp"}
OFFICE_EXT = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf"}
TEXT_EXT = {".txt"}
SUPPORTED = DIRECT_EXT | IMAGE_CONVERT_EXT | OFFICE_EXT | TEXT_EXT
PAPERS = {"a3", "a4", "a5", "a6", "letter", "legal", "tabloid", "statement"}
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

    def sumatra_settings(self) -> str:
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
        if self.mono:
            parts.append("monochrome")
        if self.paper.lower() in PAPERS:
            parts.append(f"paper={self.paper.lower()}")
        if self.orientation in ("portrait", "landscape"):
            parts.append(self.orientation)
        return ",".join(parts)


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


def _to_png(src: Path, tmp: Path) -> Path:
    from PIL import Image
    out = tmp / (src.stem + ".png")
    Image.open(src).convert("RGB").save(out)
    return out


# ---------- main entry ----------
def print_file(src: Path, opts: Options):
    if not opts.printer:
        raise PrintError("No printer selected")
    ext = src.suffix.lower()
    if ext not in SUPPORTED:
        raise PrintError(f"Can't print '{ext}' files")
    settings = opts.sumatra_settings()
    with _lock, tempfile.TemporaryDirectory(prefix="tailprint_") as t:
        tmp = Path(t)
        if ext in TEXT_EXT:
            run(["notepad.exe", "/pt", str(src), opts.printer], timeout=120)  # built into Windows
            return
        work = src
        if ext in OFFICE_EXT:
            work = _office_to_pdf(src, tmp)
        elif ext in IMAGE_CONVERT_EXT:
            work = _to_png(src, tmp)
        exe = sumatra_path()
        if not exe:
            raise PrintError("Print engine (SumatraPDF) is missing: reinstall TailPrint")
        run([exe, "-print-to", opts.printer, "-print-settings", settings, "-silent", "-exit-when-done",
             str(work)], timeout=300)


def print_test_page(printer: str):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1240, 1754  # A4 @150dpi

    def font(size):
        for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                pass
        return ImageFont.load_default()

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([60, 60, W - 60, H - 60], outline="black", width=4)
    d.text((120, 140), "TailPrint test page", fill="black", font=font(72))
    d.text((120, 260), f"Printer:  {printer}", fill="black", font=font(40))
    d.text((120, 320), f"PC:  {platform.node()}", fill="black", font=font(40))
    d.text((120, 380), datetime.datetime.now().strftime("%d %b %Y  %H:%M"), fill="black", font=font(40))
    d.text((120, 480), "If you can read this, printing from your phone works. 🎉", fill="black", font=font(34))
    colours = [("Cyan", (0, 174, 239)), ("Magenta", (236, 0, 140)), ("Yellow", (255, 242, 0)),
               ("Black", (0, 0, 0)), ("Red", (237, 28, 36)), ("Green", (0, 166, 81)), ("Blue", (46, 49, 146))]
    x = 120
    for label, c in colours:
        d.rectangle([x, 640, x + 130, 840], fill=c)
        d.text((x, 860), label, fill="black", font=font(26))
        x += 148
    for i in range(0, 256, 8):  # grey ramp
        d.rectangle([120 + i * 4, 1000, 120 + i * 4 + 32, 1100], fill=(i, i, i))
    for i in range(12):  # fine lines (nozzle check)
        d.line([120, 1240 + i * 14, W - 120, 1240 + i * 14], fill="black", width=1 + i // 4)
    out = Path(tempfile.gettempdir()) / "tailprint_test.png"
    img.save(out)
    print_file(out, Options(printer=printer))
