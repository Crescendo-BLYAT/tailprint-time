import pytest

from tailprint import updates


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
