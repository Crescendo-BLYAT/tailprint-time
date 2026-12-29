"""Stops a build when a donation link isn't one the upstream developer approved.

    py -3 .github/scripts/check_links.py

The approved links are below. Changing them, this file or the places listed here needs the developer's
own yes: see CONTRIBUTING.md. Release.cmd and the tests run this check.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PAYPAL = "https://paypal.me/CrescendoCoffeeTime"
KOFI = "https://ko-fi.com/coffeetime_with_crescendo"
# the only accounts a PayPal or Ko-fi address anywhere in the repository may name
APPROVED = {"paypal.me": "CrescendoCoffeeTime", "ko-fi.com": "coffeetime_with_crescendo"}
# the whole of the GitHub Sponsor button (Ko-fi only, on purpose)
FUNDING = ["ko_fi: coffeetime_with_crescendo"]

# what each place must link to
REQUIRED = {
    "README.md": [PAYPAL, KOFI],
    "app/tailprint/__init__.py": [PAYPAL, KOFI],
    "app/tailprint/about_ui.py": ["paypal.me/CrescendoCoffeeTime", "ko-fi.com/coffeetime_with_crescendo"],
    "app/tailprint/assets/web.html": [PAYPAL, KOFI],
    "android/app/src/main/java/com/crescendotime/tailprinttime/MainActivity.kt": [PAYPAL, KOFI],
    "ios/App/HomeView.swift": [PAYPAL, KOFI],
    "app/packaging/windows/installer.iss": [KOFI],
    "app/packaging/linux/debian/control.in": [KOFI],
    "app/packaging/linux/tailprint-time-server@.service": [KOFI],
}

# any address on a payment or donation service; group 1 is the service, group 2 the account or page
DONATION = re.compile(
    r"(?<![\w-])(paypal\.me|paypal\.com|ko-fi\.com|buymeacoffee\.com|patreon\.com|liberapay\.com|"
    r"opencollective\.com|github\.com/sponsors|cash\.app|venmo\.com|revolut\.me|buy\.stripe\.com|"
    r"donate\.stripe\.com)/([\w$.~-]+)", re.IGNORECASE)

SKIP_DIRS = {".git", ".gradle", "__pycache__", "build", "dist", "Output", "node_modules"}


def files(root):
    """The repository's files: what git tracks or would add, or every file when git isn't there."""
    git = shutil.which("git")
    if git and (root / ".git").exists():
        listed = subprocess.run([git, "-C", str(root), "ls-files", "-z", "--cached", "--others",
                                 "--exclude-standard"], capture_output=True, check=True).stdout
        return [root / name for name in listed.decode("utf-8").split("\0") if name]
    return [p for p in root.rglob("*") if not SKIP_DIRS.intersection(p.relative_to(root).parts)]


def problems(root=ROOT):
    found = []
    for name, links in REQUIRED.items():
        path = root / name
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        found += [f"{name}: the approved link {link} is missing" for link in links if link not in text]

    funding = root / ".github" / "FUNDING.yml"
    lines = funding.read_text(encoding="utf-8").split("\n") if funding.is_file() else []
    if [line.strip() for line in lines if line.strip() and not line.startswith("#")] != FUNDING:
        found.append(".github/FUNDING.yml: the Sponsor button is not the approved one")

    for path in files(root):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:       # pictures and other binary files
            continue
        for number, line in enumerate(data.decode("utf-8", "replace").split("\n"), 1):
            for service, account in DONATION.findall(line):
                if account.rstrip(".").casefold() != APPROVED.get(service.lower(), "").casefold():
                    found.append(f"{path.relative_to(root).as_posix()}:{number}: "
                                 f"{service}/{account} is not an approved donation link")
    return found


def main():
    found = problems()
    if found:
        print("Donation links differ from the approved ones:", *found, sep="\n  ", file=sys.stderr)
        print("Only the upstream developer can approve a change (see CONTRIBUTING.md).", file=sys.stderr)
        return 1
    print(f"Donation links are the approved ones: {PAYPAL}  {KOFI}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
