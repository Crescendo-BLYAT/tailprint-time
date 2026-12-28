import hashlib

import pytest

from tailprint import update_notify, updates


class Answer:
    def __init__(self, tag):
        self.tag = tag

    def raise_for_status(self):
        pass

    def json(self):
        return {"tag_name": self.tag}


@pytest.fixture
def github(tmp_path, monkeypatch):
    """What GitHub says the latest release is (None: no internet), and how often it was asked."""
    state = {"tag": "v1.5.0", "asked": 0}

    def get(url, **kw):
        state["asked"] += 1
        if state["tag"] is None:
            raise OSError("offline")
        return Answer(state["tag"])

    monkeypatch.setattr(updates.requests, "get", get)
    monkeypatch.setattr(updates, "data_dir", lambda: tmp_path)
    return state


def test_only_a_higher_version_counts():
    assert updates.newer("v1.10.0", "1.9.9")
    assert not updates.newer("1.4.7", "1.4.7")
    assert not updates.newer("1.4.6", "1.4.7")
    assert not updates.newer("nightly", "1.4.7")


def test_asks_once_a_day_and_remembers(github):
    assert updates.check("1.4.7", now=1000) == "1.5.0"
    github["tag"] = "v1.6.0"
    assert updates.check("1.4.7", now=1000 + updates.DAY - 1) == "1.5.0"
    assert github["asked"] == 1
    assert updates.check("1.4.7", now=1000 + updates.DAY) == "1.6.0"


def test_banner_goes_once_updated(github):
    updates.check("1.4.7", now=1000)
    assert updates.known("1.5.0") == ""


def test_offline_is_quiet_and_tried_again(github):
    github["tag"] = None
    assert updates.check("1.4.7", now=1000) == ""
    github["tag"] = "v1.5.0"
    assert updates.check("1.4.7", now=1001) == "1.5.0"


def test_a_servers_word_shows_at_once(github):
    github["tag"] = "v1.0.0"
    assert updates.check("1.0.0", now=1000) == ""
    assert updates.hear("1.1.0", "1.0.0") == "1.1.0"      # no waiting, and GitHub isn't asked
    assert github["asked"] == 1
    assert updates.check("1.0.0", now=1000 + updates.DAY) == "1.1.0"   # a slower GitHub answer doesn't hide it
    assert updates.latest() == "1.0.0"                    # only GitHub's answer is passed on
    assert updates.known("1.1.0") == ""
    assert updates.hear("nonsense", "1.1.0") == ""


def test_missed_releases_newest_first_with_their_installer(tmp_path, monkeypatch):
    def rel(v, **extra):
        name = f"TailPrintTime-Setup-{v}.exe"
        return {"tag_name": f"v{v}", "body": "notes", "published_at": "2026-12-28T00:00:00Z",
                "assets": [{"name": name, "size": 3, "digest": "sha256:ab", "browser_download_url": name}], **extra}

    class All(Answer):
        def json(self):
            return [rel("1.4.9"), rel("1.4.11"), rel("1.5.0", draft=True), rel("1.4.10")]

    monkeypatch.setattr(updates.requests, "get", lambda url, **kw: All(""))
    monkeypatch.setattr(updates, "data_dir", lambda: tmp_path)
    found = updates.missed("1.4.9")
    assert [r.version for r in found] == ["1.4.11", "1.4.10"]
    assert (found[0].url, found[0].sha256, found[0].date) == ("TailPrintTime-Setup-1.4.11.exe", "ab", "2026-12-28")
    assert updates.latest() == "1.4.11"


def test_only_a_whole_installer_is_run(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "data_dir", lambda: tmp_path)
    release = updates.Release("1.5.0", "", "", "url", 3, hashlib.sha256(b"abc").hexdigest())
    assert not updates.whole(release)
    updates.installer(release).parent.mkdir()
    updates.installer(release).write_bytes(b"abd")
    assert not updates.whole(release)
    updates.installer(release).write_bytes(b"abc")
    assert updates.whole(release)
    updates.tidy()
    assert not updates.installer(release).exists()


def test_each_release_is_announced_once(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "data_dir", lambda: tmp_path)
    said = []
    for version in ("", "1.5.0", "1.5.0", "1.6.0"):
        update_notify.announce(version, lambda title, text: said.append(title))
    assert said == ["Version 1.5.0 is out", "Version 1.6.0 is out"]
