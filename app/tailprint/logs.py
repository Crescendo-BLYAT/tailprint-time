"""Debug log files are only written while "Save a debug log" is turned on in settings."""
import logging
from logging.handlers import RotatingFileHandler

from .paths import data_dir

_handler = None


def apply(enabled, filename: str):
    """Start or stop writing data_dir()/filename to match the setting. Safe to call again and again."""
    global _handler
    root = logging.getLogger()
    if enabled and _handler is None:
        _handler = RotatingFileHandler(data_dir() / filename, maxBytes=200_000, backupCount=1, encoding="utf-8")
        _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(_handler)
        root.setLevel(logging.INFO)
    elif not enabled and _handler is not None:
        root.removeHandler(_handler)
        _handler.close()
        _handler = None
        root.setLevel(logging.WARNING)
