#!/usr/bin/env python3
"""Release helper used by the GitHub workflows.

  release.py version [TAG]   print the version to release: the tag's, else the top CHANGELOG.md entry
  release.py notes VERSION   print that version's section of CHANGELOG.md
  release.py stamp VERSION   write VERSION into every app before it is built
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = r"\d+\.\d+\.\d+"

# file -> the text just before and just after its version number
STAMPS = {
    "app/tailprint/__init__.py": (r'__version__ = "', '"'),
    "app/packaging/windows/installer.iss": (r'#define MyAppVersion "', '"'),
    "android/app/build.gradle.kts": (r'versionName = "', '"'),
    "ios/project.yml": (r'MARKETING_VERSION: "', '"'),
}


def sections():
    """{version: notes}, in file order, from the '## 1.2.3' headings."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    found = {}
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        heading, _, body = block.partition("\n")
        m = re.match(rf"\[?v?({VERSION})\]?(\s|$)", heading)
        if m:
            found[m.group(1)] = body.strip()
    return found


def notes(version):
    body = sections().get(version)
    if not body:
        sys.exit(f"CHANGELOG.md has no notes for {version}. Add a '## {version}' section and try again.")
    return body


def pick(tag):
    if tag:
        m = re.fullmatch(rf"v({VERSION})", tag)
        if not m:
            sys.exit(f"Tag '{tag}' should look like v1.4.0")
        version = m.group(1)
    else:
        version = next(iter(sections()), None)
        if not version:
            sys.exit("CHANGELOG.md has no '## 1.2.3' section.")
    notes(version)  # fail now, not after half an hour of building
    return version


def stamp(version):
    if not re.fullmatch(VERSION, version):
        sys.exit(f"'{version}' is not a version like 1.4.0")
    for name, (before, after) in STAMPS.items():
        path = ROOT / name
        data = path.read_bytes().decode("utf-8")
        data, count = re.subn(f"({before}){VERSION}({after})", rf"\g<1>{version}\g<2>", data)
        if count != 1:
            sys.exit(f"{name}: expected one version number, found {count}")
        path.write_bytes(data.encode("utf-8"))
        print(f"{name}: {version}")
    # Android only installs an update over an app whose versionCode is not higher. 1.4.7 -> 1040700: the last two
    # digits are left for test builds between releases
    major, minor, patch = map(int, version.split("."))
    code = major * 1000000 + minor * 10000 + patch * 100
    path = ROOT / "android/app/build.gradle.kts"
    data, count = re.subn(r"(versionCode = )\d+", rf"\g<1>{code}", path.read_bytes().decode("utf-8"))
    if count != 1:
        sys.exit(f"{path.name}: expected one versionCode, found {count}")
    path.write_bytes(data.encode("utf-8"))
    print(f"versionCode: {code}")
    # the Android app reads this to hear of a new version; it waits for the APK to exist before offering it
    apk = f"https://github.com/Crescendo-BLYAT/tailprint-time/releases/download/v{version}/TailPrintTime-{version}.apk"
    (ROOT / "update.json").write_bytes(f'{{"version": "{version}", "apk": "{apk}"}}\n'.encode("utf-8"))
    path = ROOT / "ios/project.yml"  # the iOS build number goes up with it
    data, count = re.subn(r'(CURRENT_PROJECT_VERSION: ")\d+', rf"\g<1>{code}", path.read_bytes().decode("utf-8"))
    if count != 1:
        sys.exit(f"{path.name}: expected one CURRENT_PROJECT_VERSION, found {count}")
    path.write_bytes(data.encode("utf-8"))


if __name__ == "__main__":
    command, *args = sys.argv[1:] or [""]
    if command == "version":
        print(pick(args[0] if args else ""))
    elif command == "notes" and args:
        sys.stdout.buffer.write((notes(args[0]) + "\n").encode("utf-8"))
    elif command == "stamp" and args:
        stamp(args[0])
    else:
        sys.exit(__doc__)
