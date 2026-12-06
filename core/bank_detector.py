"""
core/bank_detector.py — Heuristic detection of bank from PDF header text.
Extensible: add new banks by inserting into BANK_SIGNATURES.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Dict, List, Tuple

from core.logger import parsing_logger as log


# ─── Signature registry ───────────────────────────────────────────────────────
# Format: (bank_code, [keywords that appear in the first N lines of the PDF])
BANK_SIGNATURES: List[Tuple[str, List[str]]] = [
    ("ICICI",  ["ICICI BANK", "ICICIBANK", "ICICI"]),
    ("SBI",    ["STATE BANK OF INDIA", "SBI", "STATEBANK"]),
    ("BOB",    ["BANK OF BARODA", "BOB", "BANKOFBARODA"]),
    ("AXIS",   ["AXIS BANK", "AXISBANK"]),
    ("HDFC",   ["HDFC BANK", "HDFCBANK"]),
    ("IDFC",   ["IDFC FIRST BANK", "IDFC FIRST", "IDFCFIRSTBANK", "IDFC"]),
    ("KOTAK",  ["KOTAK MAHINDRA BANK", "KOTAK MAHINDRA", "KOTAK"]),
]


def detect_bank(raw_text: str) -> Optional[str]:
    """
    Detect bank code from raw PDF text.

    Checks the first 3000 characters (header area) against known signatures.
    Returns bank code (e.g. 'ICICI') or None if undetected.
    """
    if not raw_text:
        return None

    header = raw_text[:3000].upper()
    # Remove whitespace for better substring matching
    header_nospace = re.sub(r"\s+", "", header)

    for bank_code, keywords in BANK_SIGNATURES:
        for kw in keywords:
            kw_nospace = re.sub(r"\s+", "", kw)
            if kw_nospace in header_nospace:
                log.info("Auto-detected bank: %s (keyword='%s')", bank_code, kw)
                return bank_code

    log.warning("Bank auto-detection failed — defaulting to OTHER")
    return "OTHER"


def detect_bank_from_path(pdf_path: Path, raw_text: str = "") -> Optional[str]:
    """
    Try filename-based detection first, then text-based.
    Useful when the user names the file 'ICICI_Jan_2024.pdf'.
    """
    filename_upper = pdf_path.stem.upper()
    for bank_code, keywords in BANK_SIGNATURES:
        for kw in keywords:
            if kw.replace(" ", "") in filename_upper.replace("_", "").replace("-", ""):
                log.info("Filename-based bank detection: %s", bank_code)
                return bank_code

    return detect_bank(raw_text)
