"""
tests/test_analytics.py — Tests for analytics computation functions.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd
import numpy as np
from datetime import date, timedelta

from core import analytics as an


# ─── Helpers ──────────────────────────────────────────────────────────────────

def make_raw_transactions(n: int = 30) -> list:
    """Generate synthetic transaction dicts."""
    base_date = date(2024, 1, 1)
    txns = []
    for i in range(n):
        txn_date = base_date + timedelta(days=i * 3)
        is_credit = i % 5 == 0
        txns.append({
            "id":               i + 1,
            "date":             str(txn_date),
            "description":      f"MERCHANT_{i}" if not is_credit else "SALARY CREDIT",
            "withdrawal":       float(500 + i * 10) if not is_credit else 0.0,
            "deposit":          float(50000) if is_credit else 0.0,
            "balance":          float(100000 - i * 100),
            "bank_code":        "ICICI",
            "bank_name":        "ICICI Bank",
            "category_id":      1,
            "category_name":    "Salary" if is_credit else "Shopping",
            "transaction_type": "CREDIT" if is_credit else "DEBIT",
            "cheque_number":    None,
            "reference":        f"REF{i:06d}",
        })
    return txns


@pytest.fixture
def df():
    raw = make_raw_transactions(30)
    return an.prepare_df(raw)


# ─── prepare_df ───────────────────────────────────────────────────────────────

def test_prepare_df_returns_dataframe(df):
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 30


def test_prepare_df_derived_columns(df):
    assert "year"        in df.columns
    assert "month"       in df.columns
    assert "month_name"  in df.columns
    assert "weekday"     in df.columns
    assert "weekday_num" in df.columns


def test_prepare_df_date_sorted(df):
    dates = df["date"].tolist()
    assert dates == sorted(dates), "DataFrame should be sorted by date"


def test_prepare_df_empty_input():
    result = an.prepare_df([])
    assert result.empty


# ─── KPIs ─────────────────────────────────────────────────────────────────────

def test_get_summary_kpis_values(df):
    kpis = an.get_summary_kpis(df)

    assert kpis["total_transactions"] == 30
    assert kpis["total_deposits"]     > 0
    assert kpis["total_withdrawals"]  > 0
    assert "net_cashflow" in kpis
    assert "avg_daily_spend" in kpis


def test_get_summary_kpis_empty():
    kpis = an.get_summary_kpis(pd.DataFrame())
    assert kpis["total_deposits"]    == 0.0
    assert kpis["total_withdrawals"] == 0.0


def test_net_cashflow_calculation(df):
    kpis = an.get_summary_kpis(df)
    assert abs(kpis["net_cashflow"] - (kpis["total_deposits"] - kpis["total_withdrawals"])) < 0.01


# ─── Monthly aggregates ───────────────────────────────────────────────────────

def test_monthly_income_expense_returns_df(df):
    result = an.monthly_income_expense(df)
    assert isinstance(result, pd.DataFrame)
    assert "income"  in result.columns
    assert "expense" in result.columns


def test_monthly_income_expense_positive_values(df):
    result = an.monthly_income_expense(df)
    assert (result["income"]  >= 0).all()
    assert (result["expense"] >= 0).all()


def test_running_balance_sorted(df):
    result = an.running_balance(df)
    if not result.empty:
        dates = result["date"].tolist()
        assert dates == sorted(dates)


def test_yearly_flow_groups_by_financial_year_and_includes_returns():
    df = an.prepare_df([
        {
            "date": "2024-03-31", "deposit": 100.0, "withdrawal": 0.0,
            "category_name": "Salary",
        },
        {
            "date": "2024-04-01", "deposit": 0.0, "withdrawal": 20.0,
            "category_name": "Food",
        },
        {
            "date": "2025-03-31", "deposit": 0.0, "withdrawal": 40.0,
            "category_name": "Investment",
        },
        {
            "date": "2025-04-01", "deposit": 10.0, "withdrawal": 0.0,
            "category_name": "Investment Return",
        },
    ])

    yearly = an.yearly_flow(df).set_index("financial_year")

    assert list(yearly.index) == ["FY 2023-24", "FY 2024-25", "FY 2025-26"]
    assert yearly.loc["FY 2023-24", "income"] == 100.0
    assert yearly.loc["FY 2024-25", "expense"] == 20.0
    assert yearly.loc["FY 2024-25", "invested"] == 40.0
    assert yearly.loc["FY 2024-25", "net_savings"] == -60.0
    assert yearly.loc["FY 2025-26", "investment_return"] == 10.0
    assert yearly["transactions"].sum() == 4


# ─── Category analytics ───────────────────────────────────────────────────────

def test_spending_by_category(df):
    result = an.spending_by_category(df)
    assert isinstance(result, pd.DataFrame)
    if not result.empty:
        assert "category" in result.columns
        assert "amount"   in result.columns
        assert (result["amount"] >= 0).all()


def test_top_merchants_limit(df):
    result = an.top_merchants(df, n=5)
    assert len(result) <= 5


def test_top_merchants_sorted_descending(df):
    result = an.top_merchants(df, n=10)
    if len(result) > 1:
        totals = result["total"].tolist()
        assert totals == sorted(totals, reverse=True)


# ─── Patterns ─────────────────────────────────────────────────────────────────

def test_spending_by_weekday(df):
    result = an.spending_by_weekday(df)
    if not result.empty:
        assert "weekday" in result.columns
        assert "average" in result.columns
        assert (result["average"] >= 0).all()


def test_daily_spending(df):
    result = an.daily_spending(df)
    assert isinstance(result, pd.DataFrame)
    if not result.empty:
        assert "date"   in result.columns
        assert "amount" in result.columns


# ─── Smart detection ──────────────────────────────────────────────────────────

def test_detect_recurring_payments(df):
    result = an.detect_recurring_payments(df, min_occurrences=2)
    assert isinstance(result, pd.DataFrame)


def test_detect_salary(df):
    result = an.detect_salary(df, min_amount=10000.0)
    assert isinstance(result, pd.DataFrame)
    # Our synthetic data has SALARY CREDIT entries
    if not result.empty:
        assert "description" in result.columns
        assert "amount"      in result.columns


def test_high_value_transactions(df):
    hvt = an.high_value_transactions(df, threshold=10000.0)
    assert isinstance(hvt, pd.DataFrame)
    if not hvt.empty:
        # All rows should have at least one amount >= threshold
        mask = (hvt["withdrawal"] >= 10000.0) | (hvt["deposit"] >= 10000.0)
        assert mask.all()


def test_detect_duplicate_transactions():
    raw = [
        {
            "id": 1, "date": "2024-01-01", "description": "MERCHANT A",
            "withdrawal": 500.0, "deposit": 0.0, "balance": 9500.0,
            "bank_code": "ICICI", "bank_name": "ICICI Bank",
            "category_id": 1, "category_name": "Shopping",
            "transaction_type": "DEBIT", "cheque_number": None, "reference": "R1",
        },
        {
            "id": 2, "date": "2024-01-01", "description": "MERCHANT A",
            "withdrawal": 500.0, "deposit": 0.0, "balance": 9000.0,
            "bank_code": "ICICI", "bank_name": "ICICI Bank",
            "category_id": 1, "category_name": "Shopping",
            "transaction_type": "DEBIT", "cheque_number": None, "reference": "R2",
        },
    ]
    df = an.prepare_df(raw)
    dupes = an.detect_duplicate_transactions(df)
    assert len(dupes) == 2


def test_inactive_months():
    # Create data with a gap in months
    raw = []
    for m in [1, 3, 5]:  # Jan, Mar, May — Feb, Apr missing
        raw.append({
            "id": m, "date": f"2024-{m:02d}-15",
            "description": "TEST", "withdrawal": 100.0, "deposit": 0.0,
            "balance": 1000.0, "bank_code": "ICICI", "bank_name": "ICICI Bank",
            "category_id": 1, "category_name": "Others",
            "transaction_type": "DEBIT", "cheque_number": None, "reference": f"R{m}",
        })
    df = an.prepare_df(raw)
    inactive = an.inactive_months(df)
    assert "2024-02" in inactive
    assert "2024-04" in inactive


# ─── Edge cases ───────────────────────────────────────────────────────────────

def test_median_spend_empty():
    assert an.median_spend(pd.DataFrame()) == 0.0


def test_median_spend_value(df):
    result = an.median_spend(df)
    assert result > 0


def test_upi_summary_empty():
    result = an.upi_summary(pd.DataFrame())
    assert result == {}


def test_atm_summary_empty():
    result = an.atm_summary(pd.DataFrame())
    assert result == {}


def test_cashflow_has_net_column(df):
    result = an.cashflow_analysis(df)
    if not result.empty:
        assert "net" in result.columns


def test_investment_exclusion_and_metrics():
    # Generate some standard txns and some investment txns (FD, SIP, Investment)
    raw = [
        # standard deposit
        {"id": 1, "date": "2024-01-01", "description": "Salary", "withdrawal": 0.0, "deposit": 10000.0, "balance": 10000.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 1, "category_name": "Salary", "transaction_type": "CREDIT", "cheque_number": None, "reference": "REF1"},
        # standard spend
        {"id": 2, "date": "2024-01-02", "description": "Groceries", "withdrawal": 150.0, "deposit": 0.0, "balance": 9850.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 2, "category_name": "Food", "transaction_type": "DEBIT", "cheque_number": None, "reference": "REF2"},
        # FD investment
        {"id": 3, "date": "2024-01-03", "description": "FD Booking", "withdrawal": 2000.0, "deposit": 0.0, "balance": 7850.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 3, "category_name": "FD", "transaction_type": "DEBIT", "cheque_number": None, "reference": "REF3"},
        # SIP investment
        {"id": 4, "date": "2024-01-04", "description": "SIP Mutual Fund", "withdrawal": 1000.0, "deposit": 0.0, "balance": 6850.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 4, "category_name": "SIP", "transaction_type": "DEBIT", "cheque_number": None, "reference": "REF4"},
        # general Investment
        {"id": 5, "date": "2024-01-05", "description": "Stocks", "withdrawal": 500.0, "deposit": 0.0, "balance": 6350.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 5, "category_name": "Investment", "transaction_type": "DEBIT", "cheque_number": None, "reference": "REF5"},
        # Investment return
        {"id": 6, "date": "2024-01-06", "description": "FD Interest", "withdrawal": 0.0, "deposit": 250.0, "balance": 6600.0, "bank_code": "ICICI", "bank_name": "ICICI Bank", "category_id": 6, "category_name": "Investment Return", "transaction_type": "CREDIT", "cheque_number": None, "reference": "REF6"},
    ]
    df = an.prepare_df(raw)
    
    # 1. get_summary_kpis
    kpis = an.get_summary_kpis(df)
    assert kpis["total_deposits"] == 10250.0
    assert kpis["total_withdrawals"] == 3650.0
    assert kpis["total_spending"] == 150.0
    assert kpis["total_invested"] == 3500.0
    assert kpis["total_investment_returns"] == 250.0
    assert kpis["net_cashflow"] == 6600.0
    assert kpis["avg_daily_spend"] == 150.0 # Only groceries withdrawal counted

    # 2. daily_spending
    daily = an.daily_spending(df)
    assert len(daily) == 1
    assert daily.iloc[0]["amount"] == 150.0
    
    # 3. monthly_income_expense
    monthly = an.monthly_income_expense(df)
    assert len(monthly) == 1
    assert monthly.iloc[0]["expense"] == 150.0
    assert monthly.iloc[0]["invested"] == 3500.0
    assert monthly.iloc[0]["income"] == 10000.0
    assert monthly.iloc[0]["investment_return"] == 250.0
    assert an.monthly_trend(df).iloc[0]["net"] == 6600.0

    # 4. spending_by_category
    cat_spend = an.spending_by_category(df)
    assert len(cat_spend) == 1
    assert cat_spend.iloc[0]["category"] == "Food"
    assert cat_spend.iloc[0]["amount"] == 150.0
