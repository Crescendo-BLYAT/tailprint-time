"""Builds App/Assets.xcassets from the desktop app's images (run on the build machine)."""
import json
import shutil
from pathlib import Path

from PIL import Image

here = Path(__file__).resolve().parent
src = here.parent / "app" / "tailprint" / "assets"
out = here / "App" / "Assets.xcassets"
info = {"info": {"author": "xcode", "version": 1}}
shutil.rmtree(out, ignore_errors=True)
out.mkdir(parents=True)
(out / "Contents.json").write_text(json.dumps(info))


def imageset(name, file):
    d = out / f"{name}.imageset"
    d.mkdir()
    shutil.copy(src / file, d / file)
    (d / "Contents.json").write_text(json.dumps({"images": [{"filename": file, "idiom": "universal"}], **info}))


for name, file in [("Logo", "logo.png"), ("Cup", "tray.png"), ("kofi", "logo_kofi.png"),
                   ("paypal", "logo_paypal.png"), ("reddit", "logo_reddit.png")]:
    imageset(name, file)

# the app icon must be a 1024px square without transparency; iOS rounds the corners itself
logo = Image.open(src / "logo.png").convert("RGBA").resize((1024, 1024), Image.LANCZOS)
icon = Image.new("RGB", logo.size, (0, 0, 0))
icon.paste(logo, mask=logo)
d = out / "AppIcon.appiconset"
d.mkdir()
icon.save(d / "icon.png")
(d / "Contents.json").write_text(json.dumps(
    {"images": [{"filename": "icon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}], **info}))
