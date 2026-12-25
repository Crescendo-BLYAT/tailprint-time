import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app"))


@pytest.fixture(autouse=True)
def own_settings(tmp_path, monkeypatch):
    """Never touch the real settings of whoever runs the tests."""
    for name in ("XDG_CONFIG_HOME", "APPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "settings"))
