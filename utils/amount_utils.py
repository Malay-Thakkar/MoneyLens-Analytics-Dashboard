"""utils/amount_utils.py — Amount parsing and formatting for Indian currency."""
from __future__ import annotations

import re
from typing import Optional


def parse_amount(value) -> float:
    """
    Parse an amount from strings like '1,23,456.78', '₹500', '-200.00'.
    Returns 0.0 for empty / None / unparseable values.
    """
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        if value != value:  # nan check
            return 0.0
        return float(abs(value))  # always positive; sign determined by column

    s = str(value).strip()
    if not s or s.lower() in ("none", "nan", "nat", "-", ""):
        return 0.0

    # Remove currency symbols and spaces
    s = re.sub(r"[₹$€£\s]", "", s)
    # Remove Indian-style commas (1,23,456.78 → 123456.78)
    s = s.replace(",", "")
    # Handle Cr/Dr suffixes
    s = re.sub(r"(Cr|DR|CR|Dr)$", "", s, flags=re.IGNORECASE).strip()

    try:
        return abs(float(s))
    except ValueError:
        return 0.0


def format_amount(amount: float, symbol: str = "₹") -> str:
    """Format amount in Indian numbering system: 1,23,456.78"""
    if amount is None:
        return f"{symbol}0.00"
    negative = amount < 0
    amount = abs(amount)
    s = f"{amount:,.2f}"

    # Convert to Indian format: reprocess the integer part
    parts = s.split(".")
    integer_part = parts[0].replace(",", "")
    decimal_part = parts[1] if len(parts) > 1 else "00"

    # Indian grouping: last 3 digits, then groups of 2
    if len(integer_part) > 3:
        last3 = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        integer_part = ",".join(groups) + "," + last3
    
    formatted = f"{symbol}{integer_part}.{decimal_part}"
    return f"-{formatted}" if negative else formatted


def humanize_amount(amount: float, symbol: str = "₹") -> str:
    """Short format: ₹1.2L, ₹3.4Cr etc."""
    abs_amt = abs(amount)
    sign = "-" if amount < 0 else ""
    if abs_amt >= 1_00_00_000:
        return f"{sign}{symbol}{abs_amt/1_00_00_000:.1f}Cr"
    elif abs_amt >= 1_00_000:
        return f"{sign}{symbol}{abs_amt/1_00_000:.1f}L"
    elif abs_amt >= 1_000:
        return f"{sign}{symbol}{abs_amt/1_000:.1f}K"
    return f"{sign}{symbol}{abs_amt:,.0f}"
