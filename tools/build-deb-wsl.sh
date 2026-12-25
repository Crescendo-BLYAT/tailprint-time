#!/usr/bin/env bash
# Called by release-windows.ps1 inside WSL: build-deb-wsl.sh <app folder> <output folder>
# Builds the .deb packages from a copy in the Linux file system, because a Windows drive has no Unix
# permissions (dpkg-deb refuses them) and a Windows checkout may have CRLF line ends.
set -euo pipefail
umask 022
app="$1"; out="$2"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/app/packaging"
cp -r "$app/tailprint" "$app/requirements-linux.txt" "$work/app/"
cp -r "$app/packaging/linux" "$work/app/packaging/"
find "$work" -type d -exec chmod 755 {} +
find "$work" -type f -exec chmod 644 {} +
find "$work" -type f ! -name '*.png' -exec grep -Iq . {} \; -exec sed -i 's/\r$//' {} +

bash "$work/app/packaging/linux/build-deb.sh" all
cp "$work"/app/dist/deb/*.deb "$out/"
