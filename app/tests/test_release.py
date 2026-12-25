"""Guards the things a release depends on, so an upload of older files can't quietly undo them."""
import importlib.util
import re
import shutil

import pytest

from conftest import ROOT


@pytest.fixture
def release(tmp_path):
    """The release script, working on a copy of the files it edits."""
    spec = importlib.util.spec_from_file_location("release", ROOT / ".github/scripts/release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in [*module.STAMPS, "CHANGELOG.md"]:
        (tmp_path / "repo" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / "repo" / name)
    module.ROOT = tmp_path / "repo"
    return module


def test_every_app_takes_the_release_version(release):
    release.stamp("9.8.7")
    for name in release.STAMPS:
        assert "9.8.7" in (release.ROOT / name).read_text(encoding="utf-8")


def test_top_changelog_entry_has_notes(release):
    assert release.notes(release.pick(""))


def test_android_signing_is_still_wired_up():
    for name in ("android/app/build.gradle.kts", ".github/workflows/build-android.yml"):
        assert "ANDROID_KEYSTORE_FILE" in (ROOT / name).read_text(encoding="utf-8")


def test_fdroid_can_read_the_version_from_the_source(release):
    """F-Droid builds the tagged commit as it is, so the version has to be committed, not only stamped."""
    version = release.pick("")
    major, minor, patch = map(int, version.split("."))
    code = major * 10000 + minor * 100 + patch
    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    assert re.search(r'versionName = "([^"]+)"', gradle).group(1) == version
    assert int(re.search(r"versionCode = (\d+)", gradle).group(1)) == code
    note = ROOT / f"fastlane/metadata/android/en-US/changelogs/{code}.txt"
    assert 0 < len(note.read_text(encoding="utf-8")) <= 500
