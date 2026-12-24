#!/usr/bin/env bash
# Builds an unsigned TailPrintTime.ipa (sign it when installing, e.g. with Sideloadly). Needs a Mac with Xcode.
set -euo pipefail
cd "$(dirname "$0")"
command -v xcodegen >/dev/null || brew install xcodegen
python3 -m venv build/venv && build/venv/bin/pip install -q pillow
build/venv/bin/python make-assets.py
xcodegen
xcodebuild -project TailPrintTime.xcodeproj -target TailPrintTime -configuration Release -sdk iphoneos \
    SYMROOT="$PWD/build/device" CODE_SIGNING_ALLOWED=NO -quiet
app="build/device/Release-iphoneos/TailPrintTime.app"
# ad-hoc signature so the App Group entitlement travels inside the app for the re-signing tool
codesign -f -s - --entitlements Share/Share.entitlements "$app/PlugIns/TailPrintShare.appex"
codesign -f -s - --entitlements App/App.entitlements "$app"
rm -rf build/ipa && mkdir -p build/ipa/Payload dist
cp -R "$app" build/ipa/Payload/
(cd build/ipa && zip -qry ../../dist/TailPrintTime.ipa Payload)
echo "built ios/dist/TailPrintTime.ipa"
