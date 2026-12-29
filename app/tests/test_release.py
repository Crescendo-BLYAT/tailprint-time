"""Guards the things a release depends on, so an upload of older files can't quietly undo them."""
import importlib.util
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


def test_google_play_files_never_go_on_github():
    publish = (ROOT / "tools/publish-release.ps1").read_text(encoding="utf-8")
    assert "dist\\play" not in publish and "-Play" not in publish
    wrapper = ROOT / "Release-G.cmd"  # the developer's own, not on GitHub
    if wrapper.is_file():
        assert "-Play" in wrapper.read_text(encoding="utf-8")


def test_google_play_build_cannot_install_apps():
    overlay = (ROOT / "android/app/src/play/AndroidManifest.xml").read_text(encoding="utf-8")
    assert "REQUEST_INSTALL_PACKAGES" in overlay and 'tools:node="remove"' in overlay


def test_google_play_build_shows_one_tip_button():
    main = (ROOT / "android/app/src/main/java/com/crescendotime/tailprinttime/MainActivity.kt").read_text(encoding="utf-8")
    assert "if (BuildConfig.PLAY_STORE)" in main and "R.id.btnPaypal).visibility = View.GONE" in main
