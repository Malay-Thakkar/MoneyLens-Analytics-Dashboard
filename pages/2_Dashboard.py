"""
pages/2_Dashboard.py — Interactive dashboard with KPI cards and all charts.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta
from typing import List, Optional

import pandas as pd
import streamlit as st

from core import analytics as an
from core import dashboard as dsh
from core.config import BANK_CODES, settings
from core.database import get_db
from core.search import filter_dataframe
from utils.ui_helpers import (
    apply_global_styles,
    empty_state,
    format_inr,
    metric_card,
    page_header,
    section_divider,
)

st.set_page_config(page_title="Dashboard — SIP", page_icon="📊", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)
apply_global_styles()

db = get_db()
page_header("Dashboard", "Overview of your financial data", "📊")

# ─── Load all transactions ─────────────────────────────────────────────────────
@st.cache_data(ttl=120, show_spinner=False)
def load_transactions():
    return db.get_transactions(limit=100_000)

raw = load_transactions()
if not raw:
    empty_state("No transactions found. Upload bank statements first.", "📭")
    st.stop()

# ─── Sidebar filters ──────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🎛️ Filters")

    banks_available = list({r["bank_code"] for r in raw if r.get("bank_code")})
    selected_banks = st.multiselect(
        "Bank",
        options=banks_available,
        default=banks_available,
        format_func=lambda x: BANK_CODES.get(x, x),
    )

    cats_available = sorted({r["category_name"] for r in raw if r.get("category_name")})
    selected_cats = st.multiselect("Category", options=cats_available, default=[])

    all_dates = [pd.to_datetime(r["date"]) for r in raw if r.get("date")]
    min_d = min(all_dates).date() if all_dates else date.today() - timedelta(days=365)
    max_d = max(all_dates).date() if all_dates else date.today()

    date_range = st.date_input(
        "Date Range",
        value=(min_d, max_d),
        min_value=min_d,
        max_value=max_d,
    )

    date_from = str(date_range[0]) if len(date_range) > 0 else None
    date_to   = str(date_range[1]) if len(date_range) > 1 else None

    min_amount = st.number_input("Min Amount", value=0.0, min_value=0.0, step=100.0)
    max_amount = st.number_input("Max Amount", value=0.0, min_value=0.0, step=1000.0,
                                  help="0 = no limit")

    st.markdown("---")
    if st.button("🔄 Refresh Data", width="stretch"):
        st.cache_data.clear()
        st.rerun()

# ─── Filter in-memory ─────────────────────────────────────────────────────────
df_full = an.prepare_df(raw)
df = filter_dataframe(
    df_full,
    bank_codes=selected_banks or None,
    category_names=selected_cats or None,
    date_from=date_from,
    date_to=date_to,
    min_amount=min_amount if min_amount > 0 else None,
    max_amount=max_amount if max_amount > 0 else None,
)

if df.empty:
    empty_state("No transactions match the current filters.", "🔍")
    st.stop()

# ─── KPI Cards ────────────────────────────────────────────────────────────────
kpis = an.get_summary_kpis(df)
balance_rows = db.get_latest_bank_balances()
if selected_banks:
    balance_rows = [row for row in balance_rows if row["bank_code"] in selected_banks]
current_balance = sum(row["balance"] for row in balance_rows)

c1, c2, c3, c4, c5, c6 = st.columns(6)
with c1:
    metric_card("Total Deposits",    format_inr(kpis["total_deposits"]),   icon="💰", color="#10B981")
with c2:
    metric_card("Total Spending",    format_inr(kpis["total_spending"]),   icon="💸", color="#EF4444")
with c3:
    metric_card("Total Invested",    format_inr(kpis["total_invested"]),   icon="📈", color="#EC4899")
with c4:
    metric_card("Investment Returns", format_inr(kpis["total_investment_returns"]), icon="💹", color="#34D399")
with c5:
    metric_card("Net Cashflow",      format_inr(kpis["net_cashflow"]),     icon="🔄",
                color="#6366F1" if kpis["net_cashflow"] >= 0 else "#EF4444")
with c6:
    metric_card("Current Balance",   format_inr(current_balance),  icon="🏦", color="#F59E0B")

st.markdown("<br>", unsafe_allow_html=True)

c5, c6, c7, c8 = st.columns(4)
with c5:
    metric_card("Transactions",       f"{int(kpis['total_transactions']):,}", icon="📋", color="#06B6D4")
with c6:
    metric_card("Avg Daily Spend",    format_inr(kpis["avg_daily_spend"]),   icon="📅", color="#8B5CF6")
with c7:
    metric_card("Avg Monthly Spend",  format_inr(kpis["avg_monthly_spend"]), icon="📆", color="#EC4899")
with c8:
    metric_card("Largest Withdrawal", format_inr(kpis["largest_withdrawal"]),icon="⬇️", color="#F97316")

if balance_rows:
    st.markdown("#### Available balance by bank")
    balance_col, detail_col = st.columns([1.2, 1])
    with balance_col:
        balance_df = pd.DataFrame(balance_rows)
        st.plotly_chart(dsh.chart_bank_balances(balance_df), width="stretch")
    with detail_col:
        st.dataframe(
            pd.DataFrame([
                {
                    "Bank": row["bank_name"],
                    "Available balance": format_inr(row["balance"]),
                    "Statement date": row["date"],
                }
                for row in balance_rows
            ]),
            width="stretch",
            hide_index=True,
        )

section_divider()

# ─── Row 1: Monthly income vs expense + Running balance ───────────────────────
col_a, col_b = st.columns(2)
with col_a:
    monthly = an.monthly_income_expense(df)
    st.plotly_chart(dsh.chart_monthly_income_expense(monthly), width="stretch")
with col_b:
    balance = an.running_balance(df)
    st.plotly_chart(dsh.chart_running_balance(balance), width="stretch")

# ─── Row 2: Category pie + Category bar ───────────────────────────────────────
col_c, col_d = st.columns(2)
with col_c:
    cat_spend = an.spending_by_category(df)
    st.plotly_chart(dsh.chart_category_pie(cat_spend), width="stretch")
with col_d:
    st.plotly_chart(dsh.chart_category_bar(cat_spend), width="stretch")

# ─── Row 3: Income vs Expense trend + Cash flow ───────────────────────────────
col_e, col_f = st.columns(2)
with col_e:
    st.plotly_chart(dsh.chart_income_vs_expense(monthly), width="stretch")
with col_f:
    trend = an.monthly_trend(df)
    st.plotly_chart(dsh.chart_cashflow(trend), width="stretch")

# ─── Row 4: Daily spending + Top merchants ────────────────────────────────────
col_g, col_h = st.columns(2)
with col_g:
    daily = an.daily_spending(df)
    st.plotly_chart(dsh.chart_daily_spending(daily), width="stretch")
with col_h:
    merchants = an.top_merchants(df, 10)
    st.plotly_chart(dsh.chart_top_merchants(merchants), width="stretch")

# ─── Row 5: Weekday spending + Yearly ─────────────────────────────────────────
col_i, col_j = st.columns(2)
with col_i:
    weekday = an.spending_by_weekday(df)
    st.plotly_chart(dsh.chart_weekday_spending(weekday), width="stretch")
with col_j:
    yearly = an.yearly_expense(df)
    st.plotly_chart(dsh.chart_yearly_expense(yearly), width="stretch")

# ─── Row 6: Weekly spending + Heatmap ────────────────────────────────────────
col_k, col_l = st.columns(2)
with col_k:
    weekly = an.weekly_spending(df)
    st.plotly_chart(dsh.chart_weekly_spending(weekly), width="stretch")
with col_l:
    pivot = an.spending_heatmap_data(df)
    st.plotly_chart(dsh.chart_spending_heatmap(pivot), width="stretch")
