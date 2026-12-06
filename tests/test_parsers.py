"""
tests/test_parsers.py — Unit tests for all bank parsers using synthetic data.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd
from datetime import date

from banks.icici  import ICICIParser
from banks.sbi    import SBIParser
from banks.bob    import BOBParser
from banks.axis   import AxisParser
from banks.hdfc   import HDFCParser
from banks.idfc   import IDFCParser
from banks.kotak  import KotakParser
from banks       import get_parser
from models.transaction import Transaction


# ─── ICICI ────────────────────────────────────────────────────────────────────

def make_icici_df():
    return pd.DataFrame([
        {
            "Transaction Date": "01/01/2024",
            "Value Date":       "01/01/2024",
            "Description":      "UPI/ZOMATO/ORDER123",
            "Cheque Number":    "",
            "Debit":            "450.00",
            "Credit":           "",
            "Balance":          "12,345.67",
        },
        {
            "Transaction Date": "02/01/2024",
            "Value Date":       "02/01/2024",
            "Description":      "SALARY CREDIT JAN",
            "Cheque Number":    "",
            "Debit":            "",
            "Credit":           "85,000.00",
            "Balance":          "97,345.67",
        },
        {
            "Transaction Date": "bad-date",  # should be skipped
            "Value Date":       "",
            "Description":      "",
            "Cheque Number":    "",
            "Debit":            "100",
            "Credit":           "",
            "Balance":          "",
        },
    ])


def test_icici_parser_basic():
    parser = ICICIParser()
    txns, errors = parser.parse([make_icici_df()], document_id=1)
    assert len(txns) == 2, f"Expected 2 transactions, got {len(txns)}"
    assert txns[0].withdrawal == 450.0
    assert txns[0].description == "UPI/ZOMATO/ORDER123"
    assert txns[1].deposit == 85000.0
    assert txns[1].bank_code == "ICICI"


def test_icici_transaction_hash_unique():
    parser = ICICIParser()
    txns, _ = parser.parse([make_icici_df()], document_id=1)
    hashes = [t.txn_hash for t in txns]
    assert len(hashes) == len(set(hashes)), "Duplicate hashes found"


def test_icici_bad_row_skipped():
    parser = ICICIParser()
    txns, errors = parser.parse([make_icici_df()], document_id=1)
    # The bad-date row should be skipped, not crash
    assert len(txns) == 2


# ─── SBI ──────────────────────────────────────────────────────────────────────

def make_sbi_df():
    return pd.DataFrame([
        {
            "Transaction Date":         "03 Jan 2024",
            "Cheque Number":            "",
            "Transaction Remarks":      "UPI/9876543210/PAYMENT",
            "Withdrawal Amount (INR)":  "1,200.00",
            "Deposit Amount (INR)":     "",
            "Balance (INR)":            "45,678.90",
        },
        {
            "Transaction Date":         "04 Jan 2024",
            "Cheque Number":            "123456",
            "Transaction Remarks":      "CHEQUE DEPOSIT",
            "Withdrawal Amount (INR)":  "",
            "Deposit Amount (INR)":     "25,000.00",
            "Balance (INR)":            "70,678.90",
        },
    ])


def test_sbi_parser_basic():
    parser = SBIParser()
    txns, errors = parser.parse([make_sbi_df()], document_id=2)
    assert len(txns) == 2
    assert txns[0].withdrawal == 1200.0
    assert txns[0].bank_code == "SBI"
    assert txns[1].deposit == 25000.0
    assert txns[1].cheque_number == "123456"


# ─── BOB ──────────────────────────────────────────────────────────────────────

def make_bob_df():
    return pd.DataFrame([
        {
            "Serial No":        "1",
            "Transaction Date": "05/01/2024",
            "Value Date":       "05/01/2024",
            "Description":      "ATM WITHDRAWAL MUMBAI",
            "Cheque Number":    "",
            "Debit":            "10,000.00",
            "Credit":           "",
            "Balance":          "55,000.00",
        },
    ])


def test_bob_parser_basic():
    parser = BOBParser()
    txns, errors = parser.parse([make_bob_df()], document_id=3)
    assert len(txns) == 1
    assert txns[0].withdrawal == 10000.0
    assert txns[0].bank_code == "BOB"
    assert txns[0].transaction_type == "ATM"


# ─── Registry ─────────────────────────────────────────────────────────────────

def test_parser_registry():
    for code in ["ICICI", "SBI", "BOB", "AXIS", "HDFC", "IDFC", "KOTAK"]:
        parser = get_parser(code)
        assert parser.bank_code == code


def test_parser_unknown_bank_fallback():
    parser = get_parser("XYZ")
    # Should not raise, falls back to ICICI generic
    assert parser is not None


# ─── Amount parsing edge cases ────────────────────────────────────────────────

def test_amount_parsing_indian_format():
    from utils.amount_utils import parse_amount
    assert parse_amount("1,23,456.78") == 123456.78
    assert parse_amount("₹5,000")       == 5000.0
    assert parse_amount("0")            == 0.0
    assert parse_amount("")             == 0.0
    assert parse_amount(None)           == 0.0
    assert parse_amount("10,000 Cr")    == 10000.0
    assert parse_amount(float("nan"))   == 0.0


def test_date_parsing_all_formats():
    from utils.date_utils import parse_date
    assert parse_date("01/01/2024")   == date(2024, 1, 1)
    assert parse_date("01-01-2024")   == date(2024, 1, 1)
    assert parse_date("01 Jan 2024")  == date(2024, 1, 1)
    assert parse_date("01-Jan-2024")  == date(2024, 1, 1)
    assert parse_date("2024-01-01")   == date(2024, 1, 1)
    assert parse_date("bad string")   is None
    assert parse_date(None)           is None
    assert parse_date("")             is None


# ─── Transaction model ────────────────────────────────────────────────────────

def test_transaction_model_hash_deterministic():
    t1 = Transaction(
        date=date(2024, 1, 1),
        description="TEST TXN",
        withdrawal=100.0,
        deposit=0.0,
        balance=5000.0,
    )
    t2 = Transaction(
        date=date(2024, 1, 1),
        description="TEST TXN",
        withdrawal=100.0,
        deposit=0.0,
        balance=5000.0,
    )
    assert t1.txn_hash == t2.txn_hash


def test_transaction_amount_coercion():
    t = Transaction(
        date=date(2024, 1, 1),
        description="TEST",
        withdrawal="1,23,456.78",
        deposit="₹5,000",
    )
    assert t.withdrawal == 123456.78
    assert t.deposit == 5000.0
