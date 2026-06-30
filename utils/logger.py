"""Application-wide logging configuration.

Call :func:`get_logger` from any module to obtain a logger that writes both
to the console and to a rotating log file (path comes from settings). Using
a shared helper guarantees consistent formatting everywhere.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from config import settings

# Tracks loggers we have already configured so handlers are not added twice
# (which would otherwise cause duplicate log lines).
_CONFIGURED: set[str] = set()

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger for the given module name.

    Args:
        name: Usually ``__name__`` of the calling module.

    Returns:
        A ready-to-use :class:`logging.Logger`.
    """
    logger = logging.getLogger(name)

    if name in _CONFIGURED:
        return logger

    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(level)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # Console handler -------------------------------------------------
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    # File handler (rotates at ~1 MB, keeps 3 backups) ---------------
    try:
        os.makedirs(os.path.dirname(settings.log_file) or ".", exist_ok=True)
        file_handler = RotatingFileHandler(
            settings.log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        # If the log directory cannot be created we still log to console.
        logger.warning("Could not create log file; logging to console only.")

    # Prevent messages from also propagating to the root logger.
    logger.propagate = False

    _CONFIGURED.add(name)
    return logger
