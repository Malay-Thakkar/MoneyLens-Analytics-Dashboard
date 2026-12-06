"""
core/search.py — Full-text search across transactions.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from core.database import DatabaseManager, get_db
from core.logger import get_logger

log = get_logger("search")


def search_transactions(
    query: str,
    db: Optional[DatabaseManager] = None,
    bank_codes: Optional[List[str]] = None,
    category_ids: Optional[List[int]] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    txn_type: Optional[str] = None,
    limit: int = 500,
    offset: int = 0,
) -> List[Dict]:
    """
    Search transactions across description, reference, category, bank.
    Delegates to DatabaseManager's parameterized query.
    """
    _db = db or get_db()

    results = _db.get_transactions(
        bank_codes=bank_codes,
        category_ids=category_ids,
        date_from=date_from,
        date_to=date_to,
        search_term=query.strip() if query else None,
        txn_type=txn_type,
        min_amount=min_amount,
        max_amount=max_amount,
        limit=limit,
        offset=offset,
    )

    log.debug(
        "Search '%s': %d results (filters: bank=%s, cat=%s, dates=%s→%s)",
        query,
        len(results),
        bank_codes,
        category_ids,
        date_from,
        date_to,
    )
    return results


def filter_dataframe(
    df: pd.DataFrame,
    query: str = "",
    bank_codes: Optional[List[str]] = None,
    category_names: Optional[List[str]] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    txn_type: Optional[str] = None,
) -> pd.DataFrame:
    """
    In-memory filter on a pandas DataFrame.
    Used when the full dataset is already loaded for analytics.
    """
    if df.empty:
        return df

    result = df.copy()

    if query:
        q = query.upper()
        mask = pd.Series([False] * len(result), index=result.index)
        for col in ["description", "reference", "category_name", "cheque_number", "bank_name"]:
            if col in result.columns:
                mask |= result[col].astype(str).str.upper().str.contains(q, na=False)
        result = result[mask]

    if bank_codes:
        if "bank_code" in result.columns:
            result = result[result["bank_code"].isin(bank_codes)]

    if category_names:
        if "category_name" in result.columns:
            result = result[result["category_name"].isin(category_names)]

    if date_from and "date" in result.columns:
        result = result[result["date"] >= pd.to_datetime(date_from)]

    if date_to and "date" in result.columns:
        result = result[result["date"] <= pd.to_datetime(date_to)]

    if min_amount is not None:
        result = result[
            (result.get("withdrawal", 0) >= min_amount) |
            (result.get("deposit", 0) >= min_amount)
        ]

    if max_amount is not None:
        result = result[
            (result.get("withdrawal", 0) <= max_amount) |
            (result.get("deposit", 0) <= max_amount)
        ]

    if txn_type and txn_type != "All" and "transaction_type" in result.columns:
        result = result[result["transaction_type"] == txn_type]

    return result
