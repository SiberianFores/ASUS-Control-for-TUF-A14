"""Rotating file logging, safe inside a windowed executable."""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
from typing import Optional

from .config import app_data_dir

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def log_dir() -> str:
    path = os.path.join(app_data_dir(), "logs")
    os.makedirs(path, exist_ok=True)
    return path


def log_file() -> str:
    return os.path.join(log_dir(), "asuscontrol.log")


def setup_logging(verbose: bool = False) -> str:
    """Configure the root logger and return the log file path."""
    path = log_file()
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    try:
        file_handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=1024 * 1024, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(file_handler)
    except OSError:
        pass

    # In a --windowed PyInstaller build sys.stderr is None; only add a console
    # handler when there is a real stream behind it.
    stream: Optional[object] = getattr(sys, "stderr", None)
    if stream is not None:
        try:
            console = logging.StreamHandler(stream)
            console.setFormatter(logging.Formatter("%(levelname)-7s %(message)s"))
            root.addHandler(console)
        except (OSError, ValueError):
            pass

    logging.getLogger("asuscontrol").debug("logging to %s", path)
    return path
