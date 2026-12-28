"""Is there a newer release? GitHub is asked at most once a day, and the answer is remembered in between.
On Windows the banner opens an update page that can download the installer; nothing is downloaded until asked.
Elsewhere it opens the Releases page."""
import hashlib
import json
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from . import __version__
from .paths import data_dir

API = "https://api.github.com/repos/Crescendo-BLYAT/tailprint-time/releases/latest"  # published ones only
PAGE = "https://github.com/Crescendo-BLYAT/tailprint-time/releases/latest"
ALL = "https://api.github.com/repos/Crescendo-BLYAT/tailprint-time/releases?per_page=50"
HOUR = 60 * 60
DAY = 24 * HOUR


def _numbers(version: str):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(version).strip())
    return tuple(map(int, m.groups())) if m else None


def newer(latest: str, current: str) -> bool:
    a, b = _numbers(latest), _numbers(current)
    return bool(a and b and a > b)


def _state() -> dict:
    try:
        state = json.loads((data_dir() / "update.json").read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def known(current: str = __version__) -> str:
    """The newer version GitHub or a server has told of, or "" if this one is up to date."""
    state = _state()
    found = [v for v in (state.get("latest", ""), state.get("served", "")) if newer(v, current)]
    return max(found, key=_numbers, default="")


def latest() -> str:
    """The newest release GitHub showed the last check, or "": what a server passes on to the apps that connect."""
    value = _state().get("latest", "")
    return value if _numbers(value) else ""


def hear(version: str, current: str = __version__) -> str:
    """A server says `version` is out: show that at once, whenever GitHub was last asked. The download itself
    still only ever comes from GitHub. Returns known()."""
    if newer(version, known(current) or current):
        _save(served=version)
    return known(current)


def _save(**values):
    (data_dir() / "update.json").write_text(json.dumps({**_state(), **values}), encoding="utf-8")


def _remember(latest: str, now: float):
    _save(checked=now, latest=latest)


def check(current: str = __version__, now: float = None, max_age: float = DAY) -> str:
    """Like known(), asking GitHub first if the last answer is a day old. Failing is silent: the next call retries."""
    now = time.time() if now is None else now
    try:
        fresh = 0 <= now - float(_state()["checked"]) < max_age
    except (KeyError, TypeError, ValueError):     # never asked, or the file is damaged
        fresh = False
    if not fresh:
        try:
            r = requests.get(API, timeout=10, headers={"Accept": "application/vnd.github+json"})
            r.raise_for_status()
            latest = str(r.json()["tag_name"]).strip().lstrip("v")
            _remember(latest, now)
        except Exception:
            pass
    return known(current)


@dataclass
class Release:
    version: str
    date: str
    notes: str
    url: str = ""        # the Windows installer, "" if this release has none
    size: int = 0
    sha256: str = ""


def _release(data: dict) -> Release:
    version = str(data["tag_name"]).strip().lstrip("v")
    found = next((a for a in data.get("assets", []) if a.get("name") == f"TailPrintTime-Setup-{version}.exe"), {})
    digest = str(found.get("digest") or "")
    return Release(version, str(data.get("published_at") or "")[:10], data.get("body") or "",
                   found.get("browser_download_url", ""), found.get("size") or 0,
                   digest[7:] if digest.startswith("sha256:") else "")


def missed(current: str = __version__) -> list:
    """Every release after `current`, newest first. Raises without internet."""
    r = requests.get(ALL, timeout=15, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    found = [_release(d) for d in r.json() if not d.get("draft") and not d.get("prerelease")]
    found = sorted((x for x in found if newer(x.version, current)), key=lambda x: _numbers(x.version), reverse=True)
    _save(served="")      # GitHub's own list settles what there is to download
    _remember(found[0].version if found else current, time.time())
    return found


def first_told(version: str) -> bool:
    """True the first time it is asked about `version`, so each release is announced once, by whichever of the
    window and the tray helper sees it first."""
    if not version or _state().get("told") == version:
        return False
    _save(told=version)
    return True


def _folder() -> Path:
    return data_dir() / "updates"


def installer(release: Release) -> Path:
    return _folder() / f"TailPrintTime-Setup-{release.version}.exe"


def whole(release: Release) -> bool:
    """Is the downloaded installer here, with GitHub's size and fingerprint? A cut or altered file is never run."""
    path = installer(release)
    try:
        if release.size and path.stat().st_size != release.size:
            return False
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return False
    return not release.sha256 or digest.hexdigest() == release.sha256.lower()


def fetch(release: Release, progress=lambda percent: None):
    """Downloads the installer of `release`; raises if it doesn't arrive whole."""
    tidy()     # older versions, and half a download from before
    _folder().mkdir(parents=True, exist_ok=True)
    part = _folder() / "download.part"
    with requests.get(release.url, stream=True, timeout=30) as r:
        r.raise_for_status()
        total = release.size or int(r.headers.get("Content-Length") or 0)
        done = 0
        with part.open("wb") as f:
            for block in r.iter_content(64 * 1024):
                f.write(block)
                done += len(block)
                if total:
                    progress(min(100, done * 100 // total))
    part.replace(installer(release))
    if not whole(release):
        tidy()
        raise OSError("the download is damaged")


def tidy():
    """Removes downloaded installers, once there is nothing left to install."""
    shutil.rmtree(_folder(), ignore_errors=True)
