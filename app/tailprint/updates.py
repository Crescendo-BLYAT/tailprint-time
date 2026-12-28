"""Is there a newer release? GitHub is asked at most once a day, and the answer is remembered in between.
Nothing is downloaded: the banner only opens the Releases page."""
import json
import re
import time

import requests

from . import __version__
from .paths import data_dir

API = "https://api.github.com/repos/Crescendo-BLYAT/tailprint-time/releases/latest"  # published ones only
PAGE = "https://github.com/Crescendo-BLYAT/tailprint-time/releases/latest"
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
    """The newer version found by the last check, or "" if this one is up to date."""
    latest = _state().get("latest", "")
    return latest if newer(latest, current) else ""


def latest() -> str:
    """The newest release the last check saw, or "": what a server passes on to the apps that connect to it."""
    value = _state().get("latest", "")
    return value if _numbers(value) else ""


def heard(version: str, current: str = __version__, now: float = None) -> str:
    """A server says `version` is out. Only GitHub is believed, so ask it now rather than when the day is over,
    once an hour at most."""
    if not newer(version, known(current) or current):
        return known(current)
    return check(current, now, max_age=HOUR)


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
            (data_dir() / "update.json").write_text(json.dumps({"checked": now, "latest": latest}), encoding="utf-8")
        except Exception:
            pass
    return known(current)
