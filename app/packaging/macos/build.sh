#!/usr/bin/env bash
# Builds TailPrintTime-<version>-<arch>.pkg on a Mac: both apps into /Applications,
# the two command-line tools into /usr/local/bin. Run: bash app/packaging/macos/build.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/../.." && pwd)"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$app/tailprint/__init__.py")"
case "$(uname -m)" in arm64) arch=apple-silicon ;; *) arch=intel ;; esac
cd "$app"

python3 -m venv .venv
py="$app/.venv/bin/python"
"$py" -m pip install --quiet --upgrade pip
"$py" -m pip install --quiet -r requirements-macos.txt pyinstaller
rm -rf build/macos dist/macos

# macOS has its own logo, app icon and menu bar cup (../../../apple-assets); the other platforms keep theirs
assets="$app/build/macos/assets"
mkdir -p "$assets"
cp "$app"/tailprint/assets/* "$assets/"
cp "$app"/../apple-assets/{logo,icon,tray}.png "$assets/"

common=(--noconfirm --clean --paths "$app" --specpath "$app/build/macos"
        --add-data "$assets:tailprint/assets"
        --collect-submodules uvicorn --collect-submodules anyio --hidden-import python_multipart)

gui() {  # gui <app name> <entry script> <bundle id>
    "$py" -m PyInstaller "${common[@]}" --windowed --name "$1" --icon "$assets/icon.png" \
        --osx-bundle-identifier "$3" --collect-all customtkinter --hidden-import pystray._darwin \
        --distpath "$app/dist/macos/apps" --workpath "$app/build/macos/$3" "$here/$2"
}
cli() {  # cli <command name> <entry script>
    "$py" -m PyInstaller "${common[@]}" --onefile --console --name "$1" \
        --distpath "$app/dist/macos/bin" --workpath "$app/build/macos/$1" "$here/$2"
}
gui "TailPrint Time Server" entry_server_gui.py com.crescendo.tailprint.server
gui "TailPrint Time Client" entry_client_gui.py com.crescendo.tailprint.client
cli tailprint-time-server entry_server_cli.py
cli tailprint-time entry_client_cli.py

# version number, and "Open With" for the client; editing the plist means signing again
"$py" - "$app/dist/macos/apps" "$version" <<'PY'
import pathlib, plistlib, sys
apps, version = pathlib.Path(sys.argv[1]), sys.argv[2]
for bundle in apps.glob("*.app"):
    path = bundle / "Contents" / "Info.plist"
    info = plistlib.loads(path.read_bytes())
    info["CFBundleShortVersionString"] = info["CFBundleVersion"] = version
    if "Client" in bundle.name:
        exts = "pdf png jpg jpeg bmp gif tif tiff webp txt doc docx xls xlsx ppt pptx odt ods odp rtf".split()
        info["CFBundleDocumentTypes"] = [{"CFBundleTypeName": "Printable file", "CFBundleTypeRole": "Viewer",
                                          "LSHandlerRank": "Alternate", "CFBundleTypeExtensions": exts}]
    path.write_bytes(plistlib.dumps(info))
PY
for bundle in dist/macos/apps/*.app; do codesign --force --deep --sign - "$bundle"; done

root="$app/build/macos/root"
mkdir -p "$root/Applications" "$root/usr/local/bin" dist/macos/pkg
cp -R dist/macos/apps/*.app "$root/Applications/"
cp dist/macos/bin/tailprint-time dist/macos/bin/tailprint-time-server "$root/usr/local/bin/"
# always install into /Applications, even if another copy of the app exists elsewhere
pkgbuild --analyze --root "$root" build/macos/components.plist
i=0
while /usr/libexec/PlistBuddy -c "Set :$i:BundleIsRelocatable false" build/macos/components.plist 2>/dev/null; do i=$((i+1)); done
pkgbuild --root "$root" --component-plist build/macos/components.plist --identifier com.crescendo.tailprint \
    --version "$version" --install-location / "dist/macos/pkg/TailPrintTime-$version-$arch.pkg"
echo "built dist/macos/pkg/TailPrintTime-$version-$arch.pkg"
