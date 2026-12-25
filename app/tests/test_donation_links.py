"""The donation links stay the ones the developer approved (.github/scripts/check_links.py)."""
import importlib.util
import shutil

import pytest

from conftest import ROOT


def load():
    spec = importlib.util.spec_from_file_location("check_links", ROOT / ".github" / "scripts" / "check_links.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load()


@pytest.fixture
def copy(tmp_path):
    """Just the guarded files, in a folder of their own, to tamper with."""
    for name in [*check.REQUIRED, ".github/FUNDING.yml"]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, target)
    return tmp_path


def edit(root, name, old, new):
    path = root / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_the_repository_has_only_approved_links():
    assert check.problems() == []


def test_the_apps_use_the_approved_links():
    from tailprint import LINKS
    assert (LINKS["PayPal"], LINKS["Ko-fi"]) == (check.PAYPAL, check.KOFI)


@pytest.mark.parametrize("name", [n for n, links in check.REQUIRED.items() if check.KOFI in links])
def test_another_account_is_caught(copy, name):
    edit(copy, name, "ko-fi.com/coffeetime_with_crescendo", "ko-fi.com/" + "someone_else")
    assert any("someone_else is not an approved" in p for p in check.problems(copy))


def test_a_shortened_link_is_caught(copy):
    edit(copy, "README.md", check.PAYPAL, "https://bit.ly/abc123")
    assert any("is missing" in p for p in check.problems(copy))


def test_an_added_donation_service_is_caught(copy):
    (copy / "extra.md").write_text("https://www." + "buymeacoffee.com/" + "someone_else\n", encoding="utf-8")
    assert any("extra.md:1:" in p for p in check.problems(copy))


def test_a_changed_sponsor_button_is_caught(copy):
    with open(copy / ".github" / "FUNDING.yml", "a", encoding="utf-8") as f:
        f.write("\ncustom: https://example.com/pay\n")
    assert any("Sponsor button" in p for p in check.problems(copy))
