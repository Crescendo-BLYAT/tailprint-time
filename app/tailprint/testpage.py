"""The 'it works' test page (a PNG) used by both the server and the client."""
import datetime
import platform
from pathlib import Path


def make_png(printer: str, path: Path, via: str = ""):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1240, 1754  # A4 @150dpi

    def font(size):
        for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Helvetica.ttc"):
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                pass
        return ImageFont.load_default()

    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([60, 60, W - 60, H - 60], outline="black", width=4)
    d.text((120, 140), "TailPrint Time test page", fill="black", font=font(72))
    d.text((120, 260), f"Printer:  {printer}", fill="black", font=font(40))
    d.text((120, 320), f"From:  {via or platform.node()}", fill="black", font=font(40))
    d.text((120, 380), datetime.datetime.now().strftime("%d %b %Y  %H:%M"), fill="black", font=font(40))
    d.text((120, 480), "If you can read this, printing over Tailscale works.", fill="black", font=font(34))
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
    img.save(path)
