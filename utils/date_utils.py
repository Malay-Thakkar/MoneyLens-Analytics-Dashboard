"""utils/date_utils.py — Robust date parsing for all bank formats."""
from __future__ import annotations

from datetime import date
from typing import Optional

from dateutil import parser as dateutil_parser

# Common date formats used by Indian banks
_FORMATS = [
    "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y",
    "%d/%m/%y", "%d-%m-%y", "%Y-%m-%d", "%d.%m.%Y",
    "%d %B %Y", "%d-%B-%Y", "%b %d, %Y", "%B %d, %Y",
    "%d %b, %Y", "%d-%b-%y",
]


def parse_date(value) -> Optional[date]:
    """
    Parse a date from any common string format.
    Returns None if unparseable.
    """
    if value is None:
        return None
    if isinstance(value, date):
        return value

    s = str(value).strip()
    if not s or s.lower() in ("none", "nan", "nat", ""):
        return None

    # Try known formats first (fast path)
    import datetime
    for fmt in _FORMATS:
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue

    # Fallback: dateutil (handles most formats)
    try:
        return dateutil_parser.parse(s, dayfirst=True).date()
    except Exception:
        return None


def format_date(d: Optional[date], fmt: str = "%d %b %Y") -> str:
    if not d:
        return ""
    if isinstance(d, str):
        parsed = parse_date(d)
        return parsed.strftime(fmt) if parsed else d
    return d.strftime(fmt)
