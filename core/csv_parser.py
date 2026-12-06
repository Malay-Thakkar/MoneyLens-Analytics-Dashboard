"""
core/csv_parser.py — Multi-format CSV bank statement parser.

Auto-detects the following header formats:

  FORMAT 1 — BOB (Bank of Baroda):
    TRAN DATE | VALUE DATE | NARRATION | CHQ.NO. | WITHDRAWAL(DR) | DEPOSIT(CR) | BALANCE(INR)

  FORMAT 2 — ICICI Simple:
    DATE | MODE | PARTICULARS | DEPOSITS | WITHDRAWALS | BALANCE

  FORMAT 3 — ICICI Detailed (with S.No.):
    S No. | Value Date | Transaction Date | Cheque Number | Transaction Remarks |
    Withdrawal Amount(INR) | Deposit Amount(INR) | Balance(INR)

Auto-detection strategy:
  - Scan the first 20 rows for a header row.
  - Match normalized column names against known header signatures.
  - Map to canonical column names (date, description, withdrawal, deposit, balance).
  - Handle misaligned columns (many empty cells) by ignoring blank positional offsets.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from core.logger import parsing_logger as log


# ─── Header signature definitions ─────────────────────────────────────────────

def _norm(s: str) -> str:
    """Normalise a column name: strip, collapse whitespace, uppercase."""
    return re.sub(r"\s+", " ", str(s)).strip().upper()


# Each format defines:
#   "signature" — set of normalized column substrings that MUST be present
#   "map"       — dict of (partial match string → canonical name)
# Canonical names: date, value_date, description, cheque_number,
#                  withdrawal, deposit, balance, skip (columns to ignore)

CSV_FORMATS: List[Dict] = [
    {
        "name": "BOB",
        "bank_code": "BOB",
        "description": "Bank of Baroda — TRAN DATE / NARRATION / WITHDRAWAL(DR) / DEPOSIT(CR)",
        # Must find ALL of these in the header row
        "signature": {"TRAN DATE", "NARRATION"},
        "map": {
            # key = substring that must be in the normalised column name
            "TRAN DATE":       "date",
            "VALUE DATE":      "value_date",
            "NARRATION":       "description",
            "CHQ":             "cheque_number",      # CHQ.NO.
            "WITHDRAWAL":      "withdrawal",          # WITHDRAWAL(DR)
            "DEPOSIT":         "deposit",             # DEPOSIT(CR)
            "BALANCE":         "balance",
        },
    },
    {
        "name": "ICICI_DETAILED",
        "bank_code": "ICICI",
        "description": "ICICI Bank — S.No. / Value Date / Transaction Date / Withdrawal Amount(INR)",
        "signature": {"TRANSACTION DATE", "WITHDRAWAL AMOUNT"},
        "map": {
            "S NO":              "skip",
            "VALUE DATE":        "value_date",
            "TRANSACTION DATE":  "date",
            "CHEQUE NUMBER":     "cheque_number",
            "TRANSACTION REMARKS": "description",
            "WITHDRAWAL AMOUNT": "withdrawal",        # WITHDRAWAL AMOUNT(INR)
            "DEPOSIT AMOUNT":    "deposit",           # DEPOSIT AMOUNT(INR)
            "BALANCE":           "balance",
        },
    },
    {
        "name": "ICICI_SIMPLE",
        "bank_code": "ICICI",
        "description": "ICICI Bank — DATE / MODE / PARTICULARS / DEPOSITS / WITHDRAWALS / BALANCE",
        "signature": {"PARTICULARS", "DEPOSITS"},
        "map": {
            "DATE":          "date",
            "MODE":          "skip",
            "PARTICULARS":   "description",
            "DEPOSITS":      "deposit",
            "WITHDRAWALS":   "withdrawal",
            "BALANCE":       "balance",
        },
    },
]


@dataclass
class CSVExtractionResult:
    """Result from CSV parsing."""
    tables: List[pd.DataFrame] = field(default_factory=list)
    format_name: str = ""
    bank_code: str = ""
    errors: List[str] = field(default_factory=list)
    debug_info: List[dict] = field(default_factory=list)

    @property
    def success(self) -> bool:
        return bool(self.tables) and any(not t.empty for t in self.tables)


class CSVParser:
    """
    Parses CSV bank statements with automatic format/header detection.

    Key behaviours:
    - Tries multiple delimiters (comma, tab, pipe, semicolon).
    - Scans rows 0–19 to find the actual header row (skips metadata rows).
    - Matches normalised column names using substring matching so that
      e.g. "WITHDRAWAL(DR)" matches the "WITHDRAWAL" key.
    - Columns that don't match any known key are silently kept as-is
      (no data is lost; unknown columns are just not renamed).
    """

    def parse_bytes(self, file_bytes: bytes, filename: str) -> CSVExtractionResult:
        """
        Parse a CSV file from raw bytes.
        Returns a CSVExtractionResult with detected format and cleaned tables.
        """
        result = CSVExtractionResult()

        # ── Try to decode ──────────────────────────────────────────────────────
        text = self._decode(file_bytes, filename)
        if text is None:
            result.errors.append("Could not decode file — try UTF-8 or Latin-1 encoding.")
            return result

        # ── Try delimiters ─────────────────────────────────────────────────────
        raw_df = self._read_csv_raw(text, filename, result)
        if raw_df is None:
            result.errors.append("Could not parse CSV structure (tried comma, tab, pipe, semicolon).")
            return result

        # ── Find header row ────────────────────────────────────────────────────
        header_idx, fmt = self._detect_header_and_format(raw_df)
        if fmt is None:
            # Log what we found so user can debug
            sample_cols = list(raw_df.iloc[0] if len(raw_df) > 0 else [])
            result.errors.append(
                f"Could not recognise CSV format. "
                f"First row values: {sample_cols[:8]}. "
                f"Supported formats: BOB (TRAN DATE, NARRATION), "
                f"ICICI Simple (PARTICULARS, DEPOSITS), "
                f"ICICI Detailed (TRANSACTION DATE, WITHDRAWAL AMOUNT)."
            )
            log.warning("CSV format undetected for '%s'. Raw head:\n%s", filename, raw_df.head(5))
            return result

        result.format_name = fmt["name"]
        result.bank_code = fmt["bank_code"]
        log.info("CSV '%s': detected format '%s' (bank=%s, header_row=%d)",
                 filename, fmt["name"], fmt["bank_code"], header_idx)

        # ── Build cleaned dataframe ────────────────────────────────────────────
        df = self._build_dataframe(raw_df, header_idx, fmt, filename, result)
        if df is not None and not df.empty:
            result.tables.append(df)
            result.debug_info.append({
                "format": fmt["name"],
                "bank_code": fmt["bank_code"],
                "header_row": header_idx,
                "raw_columns": list(raw_df.iloc[header_idx]),
                "normalised_columns": list(df.columns),
                "row_count": len(df),
            })
        else:
            result.errors.append("CSV was detected but no valid rows could be extracted.")

        return result

    # ─── Decoding ────────────────────────────────────────────────────────────

    def _decode(self, file_bytes: bytes, filename: str) -> Optional[str]:
        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1252"):
            try:
                return file_bytes.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        log.error("Cannot decode '%s' with any known encoding.", filename)
        return None

    # ─── Raw CSV read (try multiple separators) ───────────────────────────────

    def _read_csv_raw(
        self, text: str, filename: str, result: CSVExtractionResult
    ) -> Optional[pd.DataFrame]:
        """
        Read the CSV without any header assumption — every row becomes a list of strings.
        We use header=None so we can find the real header ourselves.
        """
        for sep in (",", "\t", "|", ";"):
            try:
                df = pd.read_csv(
                    io.StringIO(text),
                    sep=sep,
                    header=None,
                    dtype=str,
                    keep_default_na=False,
                    on_bad_lines="skip",
                    engine="python",
                )
                # Need at least 3 columns to be a valid statement
                if df.shape[1] >= 3:
                    log.debug("CSV '%s': read with sep=%r → %d rows × %d cols",
                              filename, sep, *df.shape)
                    return df
            except Exception as exc:
                log.debug("CSV sep=%r failed for '%s': %s", sep, filename, exc)
        return None

    # ─── Header detection ─────────────────────────────────────────────────────

    def _detect_header_and_format(
        self, raw_df: pd.DataFrame
    ) -> Tuple[int, Optional[Dict]]:
        """
        Scan rows 0..19 to find the row containing known header keywords.
        Returns (header_row_index, matched_format_dict) or (-1, None).
        """
        max_scan = min(20, len(raw_df))
        for row_idx in range(max_scan):
            row_values = [_norm(v) for v in raw_df.iloc[row_idx] if str(v).strip()]
            if not row_values:
                continue

            for fmt in CSV_FORMATS:
                signature = fmt["signature"]
                # Check if ALL required signature words appear as substrings
                # in any of the row values
                matched_sigs = set()
                for sig_word in signature:
                    sig_norm = _norm(sig_word)
                    for cell in row_values:
                        if sig_norm in cell:
                            matched_sigs.add(sig_word)
                            break

                if matched_sigs == signature:
                    return row_idx, fmt

        return -1, None

    # ─── Build canonical DataFrame ────────────────────────────────────────────

    def _build_dataframe(
        self,
        raw_df: pd.DataFrame,
        header_idx: int,
        fmt: Dict,
        filename: str,
        result: CSVExtractionResult,
    ) -> Optional[pd.DataFrame]:
        """
        1. Extract the header row and data rows from the raw DataFrame.
        2. Map column names using the format's map (substring matching).
        3. Drop columns marked "skip".
        4. Clean cells.
        """
        header_row = [str(v) for v in raw_df.iloc[header_idx]]
        data_rows  = raw_df.iloc[header_idx + 1 :].reset_index(drop=True)

        if data_rows.empty:
            return None

        # ── Map each raw column to a canonical name ────────────────────────────
        col_map = self._map_columns(header_row, fmt)
        log.debug("CSV '%s' column map: %s", filename, col_map)

        # Rename columns in data_rows (columns are currently 0, 1, 2, …)
        rename = {}
        for idx, raw_col in enumerate(header_row):
            canonical = col_map.get(idx)
            if canonical and canonical != "skip":
                rename[idx] = canonical
            # else: keep original integer index (will be dropped after)

        data_rows = data_rows.rename(columns=rename)

        # Keep only canonical columns (drop integer-indexed leftovers)
        canonical_cols = [c for c in data_rows.columns if not isinstance(c, int)]
        if not canonical_cols:
            return None
        df = data_rows[canonical_cols].copy()

        # ── Clean cells ────────────────────────────────────────────────────────
        df = self._clean(df)

        # ── Drop rows where date is missing ────────────────────────────────────
        if "date" in df.columns:
            df = df[df["date"].notna() & (df["date"].str.strip() != "")]

        return df.reset_index(drop=True) if not df.empty else None

    def _map_columns(self, header_row: List[str], fmt: Dict) -> Dict[int, str]:
        """
        Return {column_index → canonical_name} using substring matching
        against the format's "map" dict.

        A raw column like "WITHDRAWAL(DR)" will match the map key "WITHDRAWAL".
        A raw column like "S NO." will match "S NO".
        Priority: longer keys match first to avoid false positives.
        """
        col_map: Dict[int, str] = {}
        map_keys = sorted(fmt["map"].keys(), key=len, reverse=True)  # longest first

        for idx, raw_col in enumerate(header_row):
            norm_col = _norm(raw_col)
            if not norm_col:
                continue
            for key in map_keys:
                key_norm = _norm(key)
                if key_norm in norm_col:
                    col_map[idx] = fmt["map"][key]
                    break  # first (longest) match wins

        return col_map

    def _clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """Strip whitespace from all string cells; replace sentinel strings with None."""
        for col in df.columns:
            df[col] = (
                df[col]
                .astype(str)
                .str.replace(r"\s+", " ", regex=True)
                .str.strip()
                .replace({"None": None, "nan": None, "": None, "NaN": None})
            )
        return df.dropna(how="all")
