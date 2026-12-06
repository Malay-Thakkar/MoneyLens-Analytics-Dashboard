"""
models/category.py — Pydantic model for transaction categories.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class Category(BaseModel):
    id: Optional[int] = None
    name: str
    color: str = "#6366F1"
    icon: str = "📌"
    is_system: bool = False
    parent_id: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class Rule(BaseModel):
    id: Optional[int] = None
    name: str
    match_type: str = "contains"   # contains | startswith | regex | fuzzy
    pattern: str
    category_id: int
    priority: int = 100
    is_active: bool = True
    hit_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
