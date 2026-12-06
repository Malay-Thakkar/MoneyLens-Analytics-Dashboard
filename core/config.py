"""
core/config.py — Application configuration using Pydantic Settings.
All runtime constants and defaults are defined here.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Dict

from pydantic import Field
from pydantic_settings import BaseSettings


# ─── Path constants ────────────────────────────────────────────────────────────
BASE_DIR: Path = Path(__file__).resolve().parent.parent
UPLOADS_DIR: Path = BASE_DIR / "uploads"
EXPORTS_DIR: Path = BASE_DIR / "exports"
MAPPINGS_DIR: Path = BASE_DIR / "mappings"
LOGS_DIR: Path = BASE_DIR / "logs"
DB_PATH: Path = BASE_DIR / "data" / "platform.db"
SCHEMA_PATH: Path = BASE_DIR / "database" / "schema.sql"

# Ensure directories exist
for _d in [UPLOADS_DIR, EXPORTS_DIR, MAPPINGS_DIR, LOGS_DIR, DB_PATH.parent]:
    _d.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Application settings — can be overridden via environment variables."""

    # App
    app_name: str = "Statement Intelligence Platform"
    app_version: str = "1.0.0"
    debug: bool = False

    # Database
    db_path: str = str(DB_PATH)

    # File limits
    max_upload_size_mb: int = 200
    allowed_extensions: List[str] = [".pdf"]

    # Categorization
    fuzzy_threshold: int = 80          # 0–100; lower = more permissive
    fuzzy_algorithm: str = "WRatio"   # RapidFuzz scorer

    # Analytics
    high_value_threshold: float = 50_000.0
    recurring_min_occurrences: int = 2
    salary_min_amount: float = 5_000.0

    # Display
    currency_symbol: str = "₹"
    date_format: str = "%d %b %Y"
    rows_per_page: int = 50

    # Logging
    log_level: str = "INFO"
    max_log_bytes: int = 10 * 1024 * 1024   # 10 MB
    log_backup_count: int = 5

    class Config:
        env_prefix = "SIP_"
        env_file = ".env"
        case_sensitive = False


# Singleton instance
settings = Settings()


# ─── Bank definitions ──────────────────────────────────────────────────────────
BANK_CODES: Dict[str, str] = {
    "ICICI":  "ICICI Bank",
    "SBI":    "State Bank of India",
    "BOB":    "Bank of Baroda",
    "AXIS":   "Axis Bank",
    "HDFC":   "HDFC Bank",
    "IDFC":   "IDFC First Bank",
    "KOTAK":  "Kotak Mahindra Bank",
    "OTHER":  "Other",
}

BANK_DISPLAY_OPTIONS: List[str] = [
    "Auto Detect",
    "ICICI Bank",
    "State Bank of India",
    "Bank of Baroda",
    "Axis Bank",
    "HDFC Bank",
    "IDFC First Bank",
    "Kotak Mahindra Bank",
    "Other",
]

BANK_NAME_TO_CODE: Dict[str, str] = {v: k for k, v in BANK_CODES.items()}

# ─── Transaction types ─────────────────────────────────────────────────────────
TRANSACTION_TYPES = [
    "DEBIT", "CREDIT", "UPI", "NEFT", "RTGS", "IMPS",
    "ATM", "EMI", "TRANSFER", "CHEQUE", "CASH", "UNKNOWN",
]

# ─── Chart color palette ───────────────────────────────────────────────────────
CHART_COLORS = [
    "#6366F1", "#EC4899", "#06B6D4", "#10B981", "#F59E0B",
    "#EF4444", "#8B5CF6", "#14B8A6", "#F97316", "#84CC16",
    "#3B82F6", "#A855F7", "#22D3EE", "#34D399", "#FB923C",
]

INCOME_COLOR = "#10B981"
EXPENSE_COLOR = "#EF4444"
BALANCE_COLOR = "#6366F1"
INVESTMENT_COLOR = "#EC4899"
