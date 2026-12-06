"""
core/logger.py — Structured logging with three rotating log files.
  - logs/parsing.log    : PDF parsing events
  - logs/dashboard.log  : Dashboard / analytics events
  - logs/error.log      : All ERROR+ events across modules
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path
from typing import Optional

from core.config import LOGS_DIR, settings

# ─── Formatters ────────────────────────────────────────────────────────────────
_FMT_VERBOSE = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-8s | %(name)-25s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
_FMT_SIMPLE = logging.Formatter(
    fmt="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def _rotating_handler(filename: str, level: int) -> logging.handlers.RotatingFileHandler:
    """Return a size-based rotating file handler."""
    path = LOGS_DIR / filename
    handler = logging.handlers.RotatingFileHandler(
        path,
        maxBytes=settings.max_log_bytes,
        backupCount=settings.log_backup_count,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(_FMT_VERBOSE)
    return handler


# ─── Shared error handler (all loggers write to error.log) ────────────────────
_error_handler = _rotating_handler("error.log", logging.ERROR)

# ─── Parsing logger ───────────────────────────────────────────────────────────
_parsing_handler = _rotating_handler("parsing.log", logging.DEBUG)
_parsing_console = logging.StreamHandler()
_parsing_console.setLevel(logging.WARNING)
_parsing_console.setFormatter(_FMT_SIMPLE)

parsing_logger = logging.getLogger("sip.parsing")
parsing_logger.setLevel(logging.DEBUG)
parsing_logger.addHandler(_parsing_handler)
parsing_logger.addHandler(_error_handler)
parsing_logger.addHandler(_parsing_console)
parsing_logger.propagate = False

# ─── Dashboard / analytics logger ─────────────────────────────────────────────
_dashboard_handler = _rotating_handler("dashboard.log", logging.DEBUG)

dashboard_logger = logging.getLogger("sip.dashboard")
dashboard_logger.setLevel(logging.DEBUG)
dashboard_logger.addHandler(_dashboard_handler)
dashboard_logger.addHandler(_error_handler)
dashboard_logger.propagate = False

# ─── General application logger ───────────────────────────────────────────────
_app_handler = _rotating_handler("app.log", logging.INFO)
_app_console = logging.StreamHandler()
_app_console.setLevel(logging.WARNING)
_app_console.setFormatter(_FMT_SIMPLE)

app_logger = logging.getLogger("sip.app")
app_logger.setLevel(logging.INFO)
app_logger.addHandler(_app_handler)
app_logger.addHandler(_error_handler)
app_logger.addHandler(_app_console)
app_logger.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a named child of the app logger."""
    return app_logger.getChild(name)
