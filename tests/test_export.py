"""Tests for transaction export functions."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.export import _prepare_export_df, export_pdf


def test_prepare_export_df_keeps_unrecognized_fields():
    df = _prepare_export_df([{"transaction_date": "2026-01-01", "details": "Payment"}])

    assert list(df.columns) == ["transaction_date", "details"]


def test_export_pdf_with_unrecognized_transaction_fields():
    pdf_data = export_pdf([{"transaction_date": "2026-01-01", "details": "Payment"}])

    assert pdf_data.startswith(b"%PDF")


def test_export_pdf_with_empty_transactions():
    pdf_data = export_pdf([])

    assert pdf_data.startswith(b"%PDF")


def test_export_pdf_with_standard_transaction_fields():
    pdf_data = export_pdf([{
        "date": "2026-01-01",
        "description": "Payment",
        "withdrawal": 10.0,
        "deposit": 0.0,
        "balance": 90.0,
        "category_name": "Shopping",
    }])

    assert pdf_data.startswith(b"%PDF")
