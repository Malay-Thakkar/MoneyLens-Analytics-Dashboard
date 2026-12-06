"""
core/analytics.py — All analytics computations as pure functions.
All functions accept a pandas DataFrame of transactions and return
DataFrames or dicts. No side effects, no DB calls.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from core.logger import dashboard_logger as log


# ─── Pre-processing ───────────────────────────────────────────────────────────

def prepare_df(transactions: List[Dict]) -> pd.DataFrame:
    """Convert list of transaction dicts to typed DataFrame."""
    if not transactions:
        return pd.DataFrame()

    df = pd.DataFrame(transactions)

    # Date column
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    df = df.sort_values("date").reset_index(drop=True)

    # Numeric
    for col in ["withdrawal", "deposit", "balance"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    # Derived columns
    df["year"]        = df["date"].dt.year
    df["month"]       = df["date"].dt.month
    df["month_name"]  = df["date"].dt.strftime("%b %Y")
    df["day"]         = df["date"].dt.day
    df["weekday"]     = df["date"].dt.day_name()
    df["weekday_num"] = df["date"].dt.dayofweek  # 0=Mon
    df["week"]        = df["date"].dt.isocalendar().week.astype(int)
    df["quarter"]     = df["date"].dt.quarter

    return df


# ─── Helpers ──────────────────────────────────────────────────────────────────

def get_investment_mask(df: pd.DataFrame) -> pd.Series:
    """Return a boolean mask identifying investment transactions (FD, SIP, Investment)."""
    if df.empty:
        return pd.Series(dtype=bool)
    if "category_name" in df.columns:
        return df["category_name"].fillna("").str.strip().str.upper().isin(
            ["FD", "SIP", "INVESTMENT"]
        )
    return pd.Series(False, index=df.index)


def get_investment_return_mask(df: pd.DataFrame) -> pd.Series:
    """Return a boolean mask for transactions categorized as investment returns."""
    if df.empty:
        return pd.Series(dtype=bool)
    if "category_name" in df.columns:
        return (
            df["category_name"]
            .fillna("")
            .str.strip()
            .str.upper()
            .eq("INVESTMENT RETURN")
        )
    return pd.Series(False, index=df.index)


# ─── KPI Summary ──────────────────────────────────────────────────────────────

def get_summary_kpis(df: pd.DataFrame) -> Dict[str, float]:
    """Return all top-level KPI values."""
    if df.empty:
        return {k: 0.0 for k in [
            "total_deposits", "total_withdrawals", "total_spending", "total_invested", "net_cashflow",
            "total_investment_returns", "current_balance", "total_transactions", "avg_daily_spend",
            "avg_monthly_spend", "largest_deposit", "largest_withdrawal",
        ]}

    total_deposits     = df["deposit"].sum()
    total_withdrawals  = df["withdrawal"].sum()
    
    # Exclude FD, SIP, and Investment from spending metrics
    inv_mask = get_investment_mask(df)
    return_mask = get_investment_return_mask(df)
    total_invested     = df[inv_mask]["withdrawal"].sum()
    total_investment_returns = df[return_mask]["deposit"].sum()
    total_spending     = total_withdrawals - total_invested
    net_cashflow       = total_deposits - total_withdrawals
    
    if "bank_code" in df.columns and "balance" in df.columns:
        latest_balances = []
        for bank in df["bank_code"].dropna().unique():
            bank_df = df[(df["bank_code"] == bank) & (df["balance"].notna())]
            if not bank_df.empty:
                latest_txn = bank_df.sort_values("date", ascending=True).iloc[-1]
                latest_balances.append(latest_txn["balance"])
        current_balance = sum(latest_balances) if latest_balances else net_cashflow
    else:
        current_balance = df["balance"].dropna().iloc[-1] if not df["balance"].dropna().empty else net_cashflow
    total_transactions = len(df)

    spending_df = df[~inv_mask]

    # Daily spend
    daily = spending_df[spending_df["withdrawal"] > 0].groupby("date")["withdrawal"].sum()
    avg_daily_spend    = daily.mean() if not daily.empty else 0.0

    # Monthly spend
    monthly = spending_df[spending_df["withdrawal"] > 0].groupby("month_name")["withdrawal"].sum()
    avg_monthly_spend  = monthly.mean() if not monthly.empty else 0.0

    return {
        "total_deposits":     total_deposits,
        "total_withdrawals":  total_withdrawals,
        "total_spending":     total_spending,
        "total_invested":     total_invested,
        "total_investment_returns": total_investment_returns,
        "net_cashflow":       net_cashflow,
        "current_balance":    current_balance,
        "total_transactions": total_transactions,
        "avg_daily_spend":    avg_daily_spend,
        "avg_monthly_spend":  avg_monthly_spend,
        "largest_deposit":    df["deposit"].max(),
        "largest_withdrawal": df["withdrawal"].max(),
    }


# ─── Monthly aggregates ───────────────────────────────────────────────────────

def monthly_income_expense(df: pd.DataFrame) -> pd.DataFrame:
    """Monthly income (deposits) and expense (withdrawals) aggregation."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    return_mask = get_investment_return_mask(df)
    df_temp = df.copy()
    
    df_temp["expense"] = df_temp["withdrawal"]
    df_temp.loc[inv_mask, "expense"] = 0.0
    
    df_temp["invested"] = 0.0
    df_temp.loc[inv_mask, "invested"] = df_temp["withdrawal"]
    df_temp["investment_return"] = 0.0
    df_temp.loc[return_mask, "investment_return"] = df_temp["deposit"]
    df_temp.loc[return_mask, "deposit"] = 0.0

    grouped = (
        df_temp.assign(period=df_temp["date"].dt.to_period("M"))
        .groupby("period")
        .agg(
            income=("deposit", "sum"),
            expense=("expense", "sum"),
            invested=("invested", "sum"),
            investment_return=("investment_return", "sum"),
        )
        .reset_index()
    )
    grouped["period_str"] = grouped["period"].astype(str)
    grouped = grouped.sort_values("period")
    return grouped


def running_balance(df: pd.DataFrame) -> pd.DataFrame:
    """Return date → balance series for sparkline/line chart."""
    if df.empty or "balance" not in df.columns:
        return pd.DataFrame()

    bal = df[df["balance"].notna()][["date", "balance"]].copy()
    bal = bal.sort_values("date").drop_duplicates("date", keep="last")
    return bal


def daily_spending(df: pd.DataFrame) -> pd.DataFrame:
    """Daily withdrawal aggregation."""
    if df.empty:
        return pd.DataFrame()
        
    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]
    
    daily = (
        spending_df[spending_df["withdrawal"] > 0]
        .groupby("date")["withdrawal"]
        .sum()
        .reset_index()
        .rename(columns={"withdrawal": "amount"})
    )
    return daily


# ─── Category analysis ────────────────────────────────────────────────────────

def spending_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Total withdrawal per category."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    cat_col = "category_name" if "category_name" in df.columns else "category_id"
    result = (
        spending_df[spending_df["withdrawal"] > 0]
        .groupby(cat_col)["withdrawal"]
        .sum()
        .reset_index()
        .rename(columns={cat_col: "category", "withdrawal": "amount"})
        .sort_values("amount", ascending=False)
    )
    return result


def income_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Total deposit per category."""
    if df.empty:
        return pd.DataFrame()

    cat_col = "category_name" if "category_name" in df.columns else "category_id"
    result = (
        df[df["deposit"] > 0]
        .groupby(cat_col)["deposit"]
        .sum()
        .reset_index()
        .rename(columns={cat_col: "category", "deposit": "amount"})
        .sort_values("amount", ascending=False)
    )
    return result


# ─── Top merchants ────────────────────────────────────────────────────────────

def top_merchants(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Top N merchants by total spending."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    result = (
        spending_df[spending_df["withdrawal"] > 0]
        .groupby("description")["withdrawal"]
        .agg(total="sum", count="count")
        .reset_index()
        .sort_values("total", ascending=False)
        .head(n)
    )
    return result


def top_income_sources(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Top N income sources by total deposit."""
    if df.empty:
        return pd.DataFrame()

    result = (
        df[df["deposit"] > 0]
        .groupby("description")["deposit"]
        .agg(total="sum", count="count")
        .reset_index()
        .sort_values("total", ascending=False)
        .head(n)
    )
    return result


# ─── Spending patterns ────────────────────────────────────────────────────────

def spending_by_weekday(df: pd.DataFrame) -> pd.DataFrame:
    """Average spending per weekday."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    result = (
        spending_df[spending_df["withdrawal"] > 0]
        .groupby("weekday")["withdrawal"]
        .agg(total="sum", count="count")
        .reset_index()
    )
    result["average"] = result["total"] / result["count"]
    result["weekday"] = pd.Categorical(result["weekday"], categories=order, ordered=True)
    result = result.sort_values("weekday")
    return result


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Month-over-month net cashflow trend."""
    if df.empty:
        return pd.DataFrame()

    mo = monthly_income_expense(df)
    if mo.empty:
        return pd.DataFrame()

    mo["net"] = (
        mo["income"] + mo["investment_return"] - mo["expense"] - mo["invested"]
    )
    mo["net_pct_change"] = mo["net"].pct_change() * 100
    return mo


def weekly_spending(df: pd.DataFrame) -> pd.DataFrame:
    """Weekly total spending."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    weekly = (
        spending_df[spending_df["withdrawal"] > 0]
        .assign(week_start=df["date"] - pd.to_timedelta(df["date"].dt.dayofweek, unit="D"))
        .groupby("week_start")["withdrawal"]
        .sum()
        .reset_index()
        .rename(columns={"week_start": "week", "withdrawal": "amount"})
    )
    return weekly


def yearly_expense(df: pd.DataFrame) -> pd.DataFrame:
    """Total expenses by year."""
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    return (
        spending_df[spending_df["withdrawal"] > 0]
        .groupby("year")["withdrawal"]
        .sum()
        .reset_index()
        .rename(columns={"withdrawal": "amount"})
    )


def yearly_flow(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate income, expenses, investments, and returns by financial year."""
    columns = [
        "financial_year",
        "income",
        "expense",
        "invested",
        "investment_return",
        "net_savings",
        "transactions",
    ]
    if df.empty:
        return pd.DataFrame(columns=columns)

    investment_mask = get_investment_mask(df)
    return_mask = get_investment_return_mask(df)
    flow = df[["date", "deposit", "withdrawal"]].copy()
    flow["financial_year_start"] = (
        flow["date"].dt.year - (flow["date"].dt.month < 4).astype(int)
    )
    flow["income"] = flow["deposit"].where(~return_mask, 0.0)
    flow["expense"] = flow["withdrawal"].where(~investment_mask, 0.0)
    flow["invested"] = flow["withdrawal"].where(investment_mask, 0.0)
    flow["investment_return"] = df["deposit"].where(return_mask, 0.0)

    yearly = (
        flow.groupby("financial_year_start")
        .agg(
            income=("income", "sum"),
            expense=("expense", "sum"),
            invested=("invested", "sum"),
            investment_return=("investment_return", "sum"),
            transactions=("date", "size"),
        )
        .reset_index()
        .sort_values("financial_year_start")
    )
    yearly["net_savings"] = (
        yearly["income"]
        + yearly["investment_return"]
        - yearly["expense"]
        - yearly["invested"]
    )
    yearly["financial_year"] = yearly["financial_year_start"].map(
        lambda start: f"FY {start}-{str(start + 1)[-2:]}"
    )
    return yearly[columns]


def cashflow_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """Monthly income vs expense with cashflow."""
    return monthly_trend(df)


# ─── Spending calendar heatmap ────────────────────────────────────────────────

def spending_heatmap_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a pivot table of daily spending: rows=day-of-month, cols=month.
    Suitable for heatmap rendering.
    """
    if df.empty:
        return pd.DataFrame()

    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]

    daily = spending_df[spending_df["withdrawal"] > 0].copy()
    daily["day_of_month"] = daily["date"].dt.day
    pivot = (
        daily.groupby(["day_of_month", "month_name"])["withdrawal"]
        .sum()
        .reset_index()
        .pivot(index="day_of_month", columns="month_name", values="withdrawal")
        .fillna(0)
    )
    return pivot


# ─── Smart analytics ──────────────────────────────────────────────────────────

def detect_recurring_payments(
    df: pd.DataFrame,
    min_occurrences: int = 2,
    amount_tolerance: float = 0.1,
) -> pd.DataFrame:
    """
    Detect recurring payments: same merchant, similar amount, monthly frequency.
    """
    if df.empty:
        return pd.DataFrame()

    debits = df[df["withdrawal"] > 0].copy()
    if debits.empty:
        return pd.DataFrame()

    # Group by description
    grouped = (
        debits.groupby("description")
        .agg(
            count=("withdrawal", "count"),
            total=("withdrawal", "sum"),
            avg_amount=("withdrawal", "mean"),
            std_amount=("withdrawal", "std"),
            first_date=("date", "min"),
            last_date=("date", "max"),
        )
        .reset_index()
    )

    # Filter: must appear multiple times and be consistent in amount
    grouped["std_amount"] = grouped["std_amount"].fillna(0)
    grouped["cv"] = grouped["std_amount"] / (grouped["avg_amount"] + 0.01)  # coefficient of variation

    recurring = grouped[
        (grouped["count"] >= min_occurrences) &
        (grouped["cv"] <= amount_tolerance)
    ].sort_values("total", ascending=False)

    return recurring


def detect_salary(
    df: pd.DataFrame,
    min_amount: float = 5000.0,
) -> pd.DataFrame:
    """
    Heuristic salary detection:
    - Large credit amounts (>= min_amount)
    - Description contains SALARY, SAL, PAYROLL, WAGES
    - Or: recurring large monthly credit
    """
    if df.empty:
        return pd.DataFrame()

    credits = df[df["deposit"] >= min_amount].copy()
    if credits.empty:
        return pd.DataFrame()

    salary_keywords = ["SALARY", "SAL/", "PAYROLL", "WAGES", "STIPEND", "CTCH", "NEFT CR"]
    upper_desc = credits["description"].str.upper()

    keyword_mask = upper_desc.str.contains("|".join(salary_keywords), na=False)
    keyword_credits = credits[keyword_mask]

    # Also find largest monthly credit
    monthly_max = (
        credits.groupby("month_name")["deposit"]
        .max()
        .reset_index()
        .rename(columns={"deposit": "amount"})
    )

    return keyword_credits[["date", "description", "deposit", "bank_name"]].rename(
        columns={"deposit": "amount"}
    ) if not keyword_credits.empty else pd.DataFrame()


def detect_subscriptions(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect monthly subscriptions (small, recurring debits):
    Netflix, Hotstar, Spotify, etc.
    """
    SUBSCRIPTION_KEYWORDS = [
        "NETFLIX", "HOTSTAR", "AMAZON PRIME", "PRIMEVIDEO", "SPOTIFY",
        "YOUTUBE PREMIUM", "APPLE", "GOOGLE PLAY", "ZEE5", "SONYLIV",
        "JIOCINEMA", "BOOKMYSHOW", "LINKEDIN", "ZOOM",
    ]
    if df.empty:
        return pd.DataFrame()

    debits = df[df["withdrawal"] > 0].copy()
    upper = debits["description"].str.upper()
    mask = upper.str.contains("|".join(SUBSCRIPTION_KEYWORDS), na=False)
    subs = debits[mask].copy()

    if subs.empty:
        return pd.DataFrame()

    summary = (
        subs.groupby("description")
        .agg(
            count=("withdrawal", "count"),
            total=("withdrawal", "sum"),
            avg_amount=("withdrawal", "mean"),
            last_date=("date", "max"),
        )
        .reset_index()
        .sort_values("total", ascending=False)
    )
    return summary


def detect_duplicate_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Find potential duplicates: same date + amount + similar description."""
    if df.empty:
        return pd.DataFrame()

    dups = df[df.duplicated(subset=["date", "withdrawal", "deposit"], keep=False)]
    return dups.sort_values(["date", "withdrawal"]) if not dups.empty else pd.DataFrame()


def high_value_transactions(df: pd.DataFrame, threshold: float = 50_000.0) -> pd.DataFrame:
    """Return transactions above threshold."""
    if df.empty:
        return pd.DataFrame()

    hvt = df[(df["withdrawal"] >= threshold) | (df["deposit"] >= threshold)].copy()
    return hvt.sort_values("date", ascending=False)


def upi_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Summarize UPI transactions."""
    if df.empty:
        return {}

    upi = df[df["transaction_type"] == "UPI"]
    return {
        "count":          len(upi),
        "total_sent":     upi["withdrawal"].sum(),
        "total_received": upi["deposit"].sum(),
        "top_merchants":  upi[upi["withdrawal"] > 0].groupby("description")["withdrawal"].sum().nlargest(5).to_dict(),
    }


def atm_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Summarize ATM transactions."""
    if df.empty:
        return {}

    atm = df[df["transaction_type"] == "ATM"]
    return {
        "count":       len(atm),
        "total":       atm["withdrawal"].sum(),
        "avg_per_txn": atm["withdrawal"].mean() if not atm.empty else 0,
        "max_single":  atm["withdrawal"].max() if not atm.empty else 0,
    }


def inactive_months(df: pd.DataFrame) -> List[str]:
    """Return months with no transactions."""
    if df.empty:
        return []

    all_months = pd.period_range(
        start=df["date"].min().to_period("M"),
        end=df["date"].max().to_period("M"),
        freq="M",
    )
    active = df["date"].dt.to_period("M").unique()
    inactive = [str(m) for m in all_months if m not in active]
    return inactive


def cash_withdrawal_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Summarize cash/ATM withdrawals."""
    if df.empty:
        return {}

    cash_mask = (
        df["transaction_type"].isin(["ATM"]) |
        df["description"].str.upper().str.contains("ATM|CASH|WITHDRAWAL", na=False)
    )
    cash = df[cash_mask & (df["withdrawal"] > 0)]

    monthly = (
        cash.groupby("month_name")["withdrawal"]
        .sum()
        .reset_index()
        .rename(columns={"withdrawal": "amount"})
    ) if not cash.empty else pd.DataFrame()

    return {
        "count":        len(cash),
        "total":        cash["withdrawal"].sum(),
        "avg":          cash["withdrawal"].mean() if not cash.empty else 0,
        "monthly":      monthly,
    }


def median_spend(df: pd.DataFrame) -> float:
    """Median transaction withdrawal amount."""
    if df.empty:
        return 0.0
    inv_mask = get_investment_mask(df)
    spending_df = df[~inv_mask]
    debits = spending_df[spending_df["withdrawal"] > 0]["withdrawal"]
    return float(debits.median()) if not debits.empty else 0.0
