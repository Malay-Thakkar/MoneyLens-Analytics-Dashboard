"""
tests/test_categorizer.py — Tests for rule engine and fuzzy auto-categorizer.
Uses an in-memory SQLite database — no file I/O needed.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import sqlite3
import tempfile
import pytest
from pathlib import Path

from core.database import DatabaseManager
from core.categorizer import Categorizer


@pytest.fixture
def db():
    """Provide a fresh DatabaseManager backed by a temp DB file."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    from core.config import SCHEMA_PATH
    dm = DatabaseManager(db_path=db_path)
    yield dm

    # Teardown
    try:
        os.unlink(db_path)
    except Exception:
        pass


@pytest.fixture
def categorizer(db):
    return Categorizer(db)


# ─── Rule engine ──────────────────────────────────────────────────────────────

def test_rule_contains_match(categorizer, db):
    food_cat = db.get_category_by_name("Food & Dining")
    assert food_cat is not None, "Default 'Food & Dining' category missing"

    cat_id = categorizer.categorize("ZOMATO ONLINE FOOD ORDER")
    assert cat_id == food_cat["id"], f"Expected Food & Dining, got cat_id={cat_id}"


def test_rule_startswith_match(categorizer, db):
    transfer_cat = db.get_category_by_name("Transfer")
    assert transfer_cat is not None

    cat_id = categorizer.categorize("NEFT/12345/SOME PAYMENT")
    assert cat_id == transfer_cat["id"]


def test_rule_upi_match(categorizer, db):
    upi_cat = db.get_category_by_name("UPI")
    assert upi_cat is not None

    cat_id = categorizer.categorize("UPI/9876543210/PAYMENT")
    assert cat_id == upi_cat["id"]


def test_salary_rule(categorizer, db):
    salary_cat = db.get_category_by_name("Salary")
    assert salary_cat is not None

    cat_id = categorizer.categorize("SALARY CREDIT JANUARY 2024")
    assert cat_id == salary_cat["id"]


def test_amazon_rule(categorizer, db):
    shopping_cat = db.get_category_by_name("Shopping")
    assert shopping_cat is not None

    cat_id = categorizer.categorize("AMAZON MARKETPLACE PURCHASE")
    assert cat_id == shopping_cat["id"]


def test_no_match_returns_others(categorizer, db):
    others_cat = db.get_category_by_name("Others")
    assert others_cat is not None

    cat_id = categorizer.categorize("XYZXYZ UNKNOWN MERCHANT 12345")
    assert cat_id == others_cat["id"]


# ─── Fuzzy mapping ────────────────────────────────────────────────────────────

def test_learn_mapping_and_retrieve(categorizer, db):
    shopping_cat = db.get_category_by_name("Shopping")
    assert shopping_cat is not None

    # Learn a new mapping
    categorizer.learn_mapping("AMAZON INDIA PVT LTD", shopping_cat["id"])

    # Fuzzy-similar descriptions should now map to Shopping
    cat_id = categorizer.categorize("AMAZON INDIA PVT", threshold=70)
    assert cat_id == shopping_cat["id"]


def test_batch_categorize(categorizer, db):
    descriptions = [
        "SWIGGY FOOD ORDER",
        "SALARY CREDIT",
        "UPI/1234567890",
        "UNKNOWN MERCHANT XYZ",
    ]
    results = categorizer.auto_categorize_batch(descriptions)
    assert len(results) == 4
    # All should be non-None (fallback to Others)
    assert all(r is not None for r in results)


def test_rule_priority_ordering(db):
    """Lower priority number should win over higher."""
    food_cat = db.get_category_by_name("Food & Dining")
    travel_cat = db.get_category_by_name("Travel")
    assert food_cat and travel_cat

    # Create two rules matching the same pattern — different priorities
    db.create_rule("High Priority", "contains", "TESTMERCHANT", food_cat["id"],   priority=1)
    db.create_rule("Low Priority",  "contains", "TESTMERCHANT", travel_cat["id"], priority=999)

    c = Categorizer(db)
    cat_id = c.categorize("TESTMERCHANT PAYMENT")
    assert cat_id == food_cat["id"], "Lower priority number (1) should win"


def test_bulk_update_category_by_description(db):
    """Keyword text should update all matching transaction descriptions to the chosen category."""
    food_cat = db.get_category_by_name("Food & Dining")
    travel_cat = db.get_category_by_name("Travel")
    assert food_cat and travel_cat

    db._execute(
        "INSERT INTO documents (filename, original_path, bank_code, file_hash, page_count, row_count, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("bulk.csv", "/tmp/bulk.csv", "ICICI", "bulk-hash", 1, 3, "processed"),
    )
    document = db._fetchone("SELECT id FROM documents WHERE file_hash=?", ("bulk-hash",))
    document_id = document["id"]

    db._execute(
        "INSERT INTO transactions (document_id, bank_code, txn_hash, date, description, withdrawal, deposit, category_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (document_id, "ICICI", "bulk-1", "2025-01-01", "ANGEL FOOD DELIVERY", 0.0, 0.0, travel_cat["id"]),
    )
    db._execute(
        "INSERT INTO transactions (document_id, bank_code, txn_hash, date, description, withdrawal, deposit, category_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (document_id, "ICICI", "bulk-2", "2025-01-02", "MONTHLY RENT", 0.0, 0.0, travel_cat["id"]),
    )
    db._execute(
        "INSERT INTO transactions (document_id, bank_code, txn_hash, date, description, withdrawal, deposit, category_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (document_id, "ICICI", "bulk-3", "2025-01-03", "ANGEL MOBILE RECHARGE", 0.0, 0.0, travel_cat["id"]),
    )

    changed = db.bulk_update_category_by_description("angel", food_cat["id"], match_type="contains")

    assert changed == 2
    rows = db._fetchall("SELECT description, category_id FROM transactions WHERE description LIKE '%ANGEL%' ORDER BY date")
    assert all(r["category_id"] == food_cat["id"] for r in rows)


def test_get_suggestion_returns_source(categorizer, db):
    suggestion = categorizer.get_suggestion("ZOMATO FOOD ORDER")
    assert suggestion is not None
    assert suggestion["source"] in ("rule", "fuzzy")
    assert suggestion["category"] is not None


def test_rule_hit_count_increments(db):
    food_cat = db.get_category_by_name("Food & Dining")
    c = Categorizer(db)

    rules_before = db.get_rules()
    zomato_rule = next((r for r in rules_before if "ZOMATO" in r["pattern"].upper()), None)
    if not zomato_rule:
        pytest.skip("Zomato rule not found in seed data")

    hit_before = zomato_rule["hit_count"]
    c.categorize("ZOMATO ORDER PLACED")
    rules_after = db.get_rules()
    zomato_rule_after = next((r for r in rules_after if r["id"] == zomato_rule["id"]), None)
    assert zomato_rule_after["hit_count"] == hit_before + 1


# ─── Edge cases ───────────────────────────────────────────────────────────────

def test_empty_description(categorizer, db):
    others = db.get_category_by_name("Others")
    result = categorizer.categorize("")
    assert result == others["id"]


def test_none_description(categorizer, db):
    others = db.get_category_by_name("Others")
    result = categorizer.categorize(None)
    assert result == others["id"]


def test_regex_rule(db):
    investment_cat = db.get_category_by_name("Investment")
    if not investment_cat:
        pytest.skip("Investment category not found")

    db.create_rule("MF Pattern", "regex", r"MUTUAL.?FUND|MF\d+", investment_cat["id"], priority=5)
    c = Categorizer(db)

    cat_id = c.categorize("HDFC MUTUALFUND SIP DEBIT")
    assert cat_id == investment_cat["id"]
