"""The sheet with a printer's QR code, to stick on or next to the printer. Held jobs come out when
their sender scans it. It holds no token, so it can be on show."""
import tempfile
from pathlib import Path

from . import waiting
from .util import ellipsize


def make(printer: str):
    """-> an A4 page (150 dpi) as a PIL image."""
    import qrcode
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1240, 1754

    def font(size, bold=False):
        names = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else \
            ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
        for name in (*names, "LiberationSans-Regular.ttf", "Helvetica.ttc"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                pass
        return ImageFont.load_default(size)

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    def centred(y, text, size, bold=False):
        while size > 20 and d.textlength(text, font=font(size, bold)) > W - 160:
            size -= 2
        text = ellipsize(text, W - 160, lambda t: d.textlength(t, font=font(size, bold)))
        d.text((W / 2, y), text, fill="black", font=font(size, bold), anchor="ma")

    centred(110, "Scan to print", 96, True)
    centred(240, printer, 56)
    qr = qrcode.QRCode(box_size=10, border=4, error_correction=qrcode.constants.ERROR_CORRECT_Q)
    qr.add_data(waiting.release_link(printer))
    qr.make(fit=True)
    code_img = qr.make_image().get_image().convert("RGB").resize((820, 820), Image.NEAREST)
    img.paste(code_img, ((W - 820) // 2, 340))
    code = waiting.release_code(printer)
    centred(1185, f"{code[:4]}-{code[4:]}", 84, True)
    centred(1340, "Open TailPrint Time on the phone you sent from,", 38)
    centred(1395, "tap Waiting prints, then Scan printer QR.", 38)
    centred(1600, "TailPrint Time", 34, True)
    return img


def print_sheet(printer: str):
    from . import printing
    with tempfile.TemporaryDirectory(prefix="tailprint_qr_") as t:
        path = Path(t) / "tailprint_qr.png"
        make(printer).save(path)
        printing.print_file(path, printing.Options(printer=printer))
