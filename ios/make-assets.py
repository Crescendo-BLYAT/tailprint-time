"""Builds App/Assets.xcassets from the desktop app's images (run on the build machine)."""
import json
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
src = here.parent / "app" / "tailprint" / "assets"      # donation logos
apple = here.parent / "apple-assets"                     # logo, app icon and cup for Apple devices
out = here / "App" / "Assets.xcassets"
info = {"info": {"author": "xcode", "version": 1}}
shutil.rmtree(out, ignore_errors=True)
out.mkdir(parents=True)
(out / "Contents.json").write_text(json.dumps(info))


def imageset(name, file, folder=src):
    d = out / f"{name}.imageset"
    d.mkdir()
    shutil.copy(folder / file, d / file)
    (d / "Contents.json").write_text(json.dumps({"images": [{"filename": file, "idiom": "universal"}], **info}))


imageset("Logo", "logo.png", apple)
imageset("Cup", "tray.png", apple)
for name, file in [("kofi", "logo_kofi.png"), ("paypal", "logo_paypal.png"), ("reddit", "logo_reddit.png")]:
    imageset(name, file)

# the app icon is a 1024px square without transparency; iOS rounds the corners itself
d = out / "AppIcon.appiconset"
d.mkdir()
shutil.copy(apple / "appicon-ios.png", d / "icon.png")
(d / "Contents.json").write_text(json.dumps(
    {"images": [{"filename": "icon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}], **info}))
