"""
models/transaction.py — Pydantic model for a normalized bank transaction.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator
import hashlib


class Transaction(BaseModel):
    """Canonical transaction schema output by all bank parsers."""

    # Core fields
    date: date
    value_date: Optional[date] = None
    description: str
    cheque_number: Optional[str] = None
    withdrawal: float = 0.0
    deposit: float = 0.0
    balance: Optional[float] = None
    reference: Optional[str] = None
    transaction_type: str = "UNKNOWN"

    # Context fields (set by orchestrator)
    bank_name: str = ""
    bank_code: str = ""
    document_id: Optional[int] = None
    category_id: Optional[int] = None
    notes: Optional[str] = None
    is_duplicate: bool = False

    # DB fields
    id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @field_validator("withdrawal", "deposit", mode="before")
    @classmethod
    def coerce_amount(cls, v) -> float:
        """Accept strings like '1,23,456.78' and convert to float."""
        if v is None or v == "" or v != v:  # nan check
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        cleaned = str(v).replace(",", "").replace("₹", "").strip()
        try:
            return float(cleaned) if cleaned else 0.0
        except ValueError:
            return 0.0

    @field_validator("balance", mode="before")
    @classmethod
    def coerce_balance(cls, v) -> Optional[float]:
        if v is None or v == "" or (isinstance(v, float) and v != v):
            return None
        if isinstance(v, (int, float)):
            return float(v)
        cleaned = str(v).replace(",", "").replace("₹", "").strip()
        try:
            return float(cleaned) if cleaned else None
        except ValueError:
            return None

    @field_validator("description", mode="before")
    @classmethod
    def clean_description(cls, v) -> str:
        return str(v).strip() if v else ""

    @property
    def amount(self) -> float:
        """Net amount — positive for deposit, negative for withdrawal."""
        return self.deposit - self.withdrawal

    @property
    def txn_hash(self) -> str:
        """SHA-256 hash for deduplication."""
        key = f"{self.date}|{self.description}|{self.withdrawal}|{self.deposit}|{self.balance}"
        return hashlib.sha256(key.encode()).hexdigest()

    @property
    def is_credit(self) -> bool:
        return self.deposit > 0

    @property
    def is_debit(self) -> bool:
        return self.withdrawal > 0

    model_config = {"from_attributes": True}
