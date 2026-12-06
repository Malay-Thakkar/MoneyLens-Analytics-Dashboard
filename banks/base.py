"""
banks/base.py — Abstract base class for all bank statement parsers.

Every bank parser must subclass BankParser and implement `parse()`.
The output schema is fixed — every parser must return Transaction objects.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import List, Optional, Tuple

import pandas as pd

from models.transaction import Transaction
from utils.date_utils import parse_date
from utils.amount_utils import parse_amount
from core.logger import parsing_logger as log


class BankParser(ABC):
    """Base class for all bank statement parsers."""

    bank_code: str = "OTHER"
    bank_name: str = "Other"

    # Subclasses declare their expected column aliases
    DATE_ALIASES: List[str] = []
    VALUE_DATE_ALIASES: List[str] = []
    DESCRIPTION_ALIASES: List[str] = []
    CHEQUE_ALIASES: List[str] = []
    WITHDRAWAL_ALIASES: List[str] = []
    DEPOSIT_ALIASES: List[str] = []
    BALANCE_ALIASES: List[str] = []
    REFERENCE_ALIASES: List[str] = []

    # Ordered list of canonical column names, used for positional fallback
    # when pdfplumber doesn't capture the header row.
    # Use None for columns to skip (e.g. serial number).
    COLUMN_ORDER: List[Optional[str]] = []

    # ─── Template method ──────────────────────────────────────────────────────

    def parse(
        self,
        tables: List[pd.DataFrame],
        document_id: Optional[int] = None,
    ) -> Tuple[List[Transaction], List[str]]:
        """
        Parse extracted tables into a list of Transaction objects.

        Returns (transactions, errors).
        Never raises — errors are collected and returned.
        """
        transactions: List[Transaction] = []
        errors: List[str] = []

        for table_idx, df in enumerate(tables):
            try:
                mapped_df = self._map_columns(df)
                if mapped_df is None:
                    log.debug("Table %d skipped — column mapping failed", table_idx)
                    continue

                for row_idx, row in mapped_df.iterrows():
                    try:
                        txn = self._parse_row(row, document_id)
                        if txn:
                            transactions.append(txn)
                    except Exception as exc:
                        msg = f"Row {row_idx}: {exc} — data: {dict(row)}"
                        log.warning("Parse error: %s", msg)
                        errors.append(msg)
            except Exception as exc:
                msg = f"Table {table_idx} parse failed: {exc}"
                log.error(msg)
                errors.append(msg)

        log.info(
            "%s: parsed %d transactions, %d errors",
            self.bank_name,
            len(transactions),
            len(errors),
        )
        return transactions, errors

    # ─── Column mapping ───────────────────────────────────────────────────────

    @staticmethod
    def _norm(s: str) -> str:
        """Normalise a string the same way pdf_parser does: uppercase + collapse whitespace."""
        import re
        return re.sub(r"\s+", " ", str(s)).strip().upper()

    # Canonical column names produced by the CSV parser
    _CANONICAL_COLS = {"date", "description", "withdrawal", "deposit", "balance"}

    def _map_columns(self, df: pd.DataFrame) -> Optional[pd.DataFrame]:
        """
        Map raw (normalised) column names → canonical names.

        Strategy:
          0. Pre-mapped fast-path: if the CSV parser already produced canonical
             column names (date + description at minimum), return df as-is.
          1. Named matching: look for known aliases in column headers.
          2. Positional fallback: if >60% of columns are unnamed (COL_N) and
             the bank defines COLUMN_ORDER, assign names by position.
        Returns None if the table cannot be identified as a transaction table.
        """
        import re

        # ── Strategy 0: already canonical (CSV parser pre-mapped) ─────────────
        existing = set(df.columns)
        if "date" in existing and "description" in existing:
            log.debug(
                "%s _map_columns: columns already canonical — skipping alias search. "
                "Columns: %s",
                self.bank_name, list(df.columns),
            )
            return df

        col_map: dict = {}
        cols_norm = {self._norm(c): c for c in df.columns}

        log.debug(
            "%s _map_columns: available columns = %s",
            self.bank_name, list(cols_norm.keys()),
        )

        def find(aliases: list) -> Optional[str]:
            for alias in aliases:
                alias_norm = self._norm(alias)
                if alias_norm in cols_norm:
                    return cols_norm[alias_norm]
                for col_norm, col_orig in cols_norm.items():
                    if alias_norm in col_norm:
                        return col_orig
            return None

        date_col = find(self.DATE_ALIASES)
        desc_col = find(self.DESCRIPTION_ALIASES)

        # ── Named matching succeeded ───────────────────────────────────────────
        if date_col and desc_col:
            col_map[date_col] = "date"
            val_date_col = find(self.VALUE_DATE_ALIASES)
            if val_date_col and val_date_col != date_col:
                col_map[val_date_col] = "value_date"
            col_map[desc_col] = "description"
            for aliases, canon in [
                (self.CHEQUE_ALIASES,     "cheque_number"),
                (self.WITHDRAWAL_ALIASES, "withdrawal"),
                (self.DEPOSIT_ALIASES,    "deposit"),
                (self.BALANCE_ALIASES,    "balance"),
                (self.REFERENCE_ALIASES,  "reference"),
            ]:
                c = find(aliases)
                if c:
                    col_map[c] = canon
            log.debug("%s column map (named): %s", self.bank_name, col_map)
            return df.rename(columns=col_map)

        # ── Positional fallback ────────────────────────────────────────────────
        # Triggered when pdfplumber didn't include the header row in the table,
        # so most column names are COL_N (empty cells from the first data row).
        unnamed_count = sum(
            1 for c in df.columns if re.match(r"^COL_\d+$", str(c))
        )
        unnamed_ratio = unnamed_count / max(len(df.columns), 1)

        if unnamed_ratio >= 0.5 and self.COLUMN_ORDER:
            log.warning(
                "%s: Named mapping failed (%d/%d unnamed). "
                "Trying positional fallback with COLUMN_ORDER=%s. "
                "Actual columns: %s",
                self.bank_name,
                unnamed_count,
                len(df.columns),
                self.COLUMN_ORDER,
                list(df.columns),
            )
            return self._map_by_position(df)

        # Both strategies failed
        log.warning(
            "%s: Could not map columns. "
            "date_col=%s, desc_col=%s. Available: %s",
            self.bank_name, date_col, desc_col, list(cols_norm.keys()),
        )
        return None

    def _map_by_position(self, df: pd.DataFrame) -> Optional[pd.DataFrame]:
        """
        Assign canonical column names by position using COLUMN_ORDER.

        Handles cases where the number of extracted columns differs from expected:
        - Tries matching from index 0 first.
        - If first column looks like a serial number (all numeric/empty), skips it.
        """
        if not self.COLUMN_ORDER:
            return None

        n_df   = len(df.columns)
        n_exp  = len(self.COLUMN_ORDER)

        # Try two alignments: starting at offset=0, then offset=1 (skip S.No.)
        for offset in range(min(2, n_exp)):
            order = self.COLUMN_ORDER[offset:]
            rename_map: dict = {}
            for i, canon in enumerate(order):
                if i < n_df:
                    rename_map[df.columns[i]] = canon

            candidate = df.rename(columns=rename_map)

            # Validate: date column must parse, description must be non-empty
            if "date" in candidate.columns and "description" in candidate.columns:
                # Quick sanity: check first non-null date cell
                date_vals = candidate["date"].dropna()
                if not date_vals.empty:
                    from utils.date_utils import parse_date
                    sample = parse_date(str(date_vals.iloc[0]))
                    if sample is not None:
                        log.info(
                            "%s: Positional mapping succeeded (offset=%d). "
                            "Mapped %d columns.",
                            self.bank_name, offset, len(rename_map),
                        )
                        return candidate

        log.warning(
            "%s: Positional mapping also failed. "
            "df has %d columns, COLUMN_ORDER has %d entries.",
            self.bank_name, n_df, n_exp,
        )
        return None

    # ─── Row parsing ──────────────────────────────────────────────────────────

    def _parse_row(self, row: pd.Series, document_id: Optional[int]) -> Optional[Transaction]:
        """Parse a single mapped row into a Transaction. Override for custom logic."""
        date_val = parse_date(row.get("date"))
        if not date_val:
            return None

        description = str(row.get("description", "")).strip()
        if not description or description.lower() in ("none", "nan", ""):
            return None

        txn = Transaction(
            date=date_val,
            value_date=parse_date(row.get("value_date")),
            description=description,
            cheque_number=self._clean_str(row.get("cheque_number")),
            withdrawal=parse_amount(row.get("withdrawal")),
            deposit=parse_amount(row.get("deposit")),
            balance=parse_amount(row.get("balance")) or None,
            reference=self._clean_str(row.get("reference")),
            transaction_type=self._infer_type(description, row),
            bank_name=self.bank_name,
            bank_code=self.bank_code,
            document_id=document_id,
        )
        return txn

    def _infer_type(self, description: str, row: pd.Series) -> str:
        """Infer transaction type from description keywords."""
        upper = description.upper()
        if "UPI/" in upper or upper.startswith("UPI"):
            return "UPI"
        elif "NEFT" in upper:
            return "NEFT"
        elif "RTGS" in upper:
            return "RTGS"
        elif "IMPS" in upper:
            return "IMPS"
        elif "ATM" in upper:
            return "ATM"
        elif "EMI" in upper:
            return "EMI"
        elif "SALARY" in upper or "SAL/" in upper:
            return "CREDIT"
        elif row.get("cheque_number") and str(row.get("cheque_number", "")).strip():
            return "CHEQUE"
        elif row.get("deposit", 0) and parse_amount(row.get("deposit")) > 0:
            return "CREDIT"
        elif row.get("withdrawal", 0) and parse_amount(row.get("withdrawal")) > 0:
            return "DEBIT"
        return "UNKNOWN"

    @staticmethod
    def _clean_str(value) -> Optional[str]:
        if value is None:
            return None
        s = str(value).strip()
        return s if s and s.lower() not in ("none", "nan", "") else None
