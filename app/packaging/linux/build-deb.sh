#!/usr/bin/env bash
# Builds tailprint-time_<version>_<arch>.deb  (amd64 = PCs, arm64 / armhf = Raspberry Pi 64-bit / 32-bit OS)
# Usage: ./build-deb.sh [amd64|arm64|armhf|all]      Output: app/dist/deb/
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="$(cd "$here/../.." && pwd)"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$app/tailprint/__init__.py")"
target="${1:-all}"
if [ "$target" = "all" ]; then archs="amd64 arm64 armhf"; else archs="$target"; fi
out="$app/dist/deb"; mkdir -p "$out"

for arch in $archs; do
    pkg="$app/build/deb/tailprint-time_${version}_${arch}"
    rm -rf "$pkg"
    mkdir -p "$pkg/DEBIAN" "$pkg/opt/tailprint-time/lib" "$pkg/usr/bin" \
             "$pkg/usr/share/applications" "$pkg/lib/systemd/system"

    cp -r "$app/tailprint" "$pkg/opt/tailprint-time/lib/"
    find "$pkg" -name __pycache__ -prune -exec rm -rf {} +
    cp "$app/requirements-linux.txt" "$pkg/opt/tailprint-time/requirements.txt"

    wrap() {  # wrap <command> <python module>
        cat > "$pkg/usr/bin/$1" <<WRAP
#!/bin/sh
PY=/opt/tailprint-time/venv/bin/python
[ -x "\$PY" ] || { echo "TailPrint Time isn't fully installed. Run: sudo dpkg --configure -a" >&2; exit 1; }
export PYTHONPATH=/opt/tailprint-time/lib
exec "\$PY" -m tailprint.$2 "\$@"
WRAP
        chmod 755 "$pkg/usr/bin/$1"
    }
    wrap tailprint-time-server server_cli
    wrap tailprint-time-server-gui server_gui_main
    wrap tailprint-time client_cli
    wrap tailprint-time-gui client_gui_main

    for s in 48 64 128 256; do
        install -D -m 644 "$here/icons/tailprint-time-$s.png" \
            "$pkg/usr/share/icons/hicolor/${s}x${s}/apps/tailprint-time.png"
    done
    # CUPS plug-in: backend + printer description (queues are created with `tailprint-time cups add`)
    install -D -m 755 "$here/cups/tailprint" "$pkg/usr/lib/cups/backend/tailprint"
    install -D -m 644 "$here/cups/tailprint.ppd" "$pkg/usr/share/tailprint-time/tailprint.ppd"
    install -m 644 "$here/tailprint-time.desktop" "$here/tailprint-time-server.desktop" "$pkg/usr/share/applications/"
    install -m 644 "$here/tailprint-time-server@.service" "$pkg/lib/systemd/system/"

    size="$(du -sk "$pkg" | cut -f1)"
    sed -e "s/@VERSION@/$version/" -e "s/@ARCH@/$arch/" -e "s/@SIZE@/$size/" "$here/debian/control.in" > "$pkg/DEBIAN/control"
    install -m 755 "$here/debian/postinst" "$here/debian/postrm" "$pkg/DEBIAN/"

    dpkg-deb --build --root-owner-group "$pkg" "$out/tailprint-time_${version}_${arch}.deb" >/dev/null
    echo "built $out/tailprint-time_${version}_${arch}.deb"
done
