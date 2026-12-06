"""
models/document.py — Pydantic model for an uploaded bank statement document.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel


class Document(BaseModel):
    id: Optional[int] = None
    filename: str
    original_path: str
    bank_code: str
    file_hash: str
    page_count: int = 0
    row_count: int = 0
    status: str = "pending"       # pending | processing | success | failed
    error_message: Optional[str] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
