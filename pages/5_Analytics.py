"""
pages/5_Analytics.py — Deep-dive analytics: recurring, salary, subscriptions, etc.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import streamlit as st

from core import analytics as an
from core import dashboard as dsh
from core.config import settings
from core.database import get_db
from utils.amount_utils import format_amount
from utils.ui_helpers import (
    apply_global_styles,
    empty_state,
    metric_card,
    page_header,
    section_divider,
)

st.set_page_config(page_title="Analytics — SIP", page_icon="🔬", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)
apply_global_styles()

db = get_db()
page_header("Analytics", "Smart insights: patterns, anomalies, and summaries", "🔬")

sym = st.session_state.get("currency_symbol", "₹")

# ─── Load ─────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=120, show_spinner=False)
def load_data():
    return db.get_transactions(limit=100_000)

raw = load_data()
if not raw:
    empty_state("No transactions found. Upload bank statements first.", "📭")
    st.stop()

df = an.prepare_df(raw)

tabs = st.tabs([
    "📊 Spend Summary", "🔁 Recurring", "💼 Salary", "📱 Subscriptions",
    "🏧 ATM & UPI", "⚠️ Anomalies", "📅 Patterns",
])

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Spend Summary
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[0]:
    kpis = an.get_summary_kpis(df)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        metric_card("Total Deposits",    format_amount(kpis["total_deposits"], sym),    icon="💰", color="#10B981")
    with c2:
        metric_card("Total Spending",    format_amount(kpis["total_spending"], sym),    icon="💸", color="#EF4444")
    with c3:
        metric_card("Total Invested",    format_amount(kpis["total_invested"], sym),    icon="📈", color="#EC4899")
    with c4:
        metric_card("Median Spend",      format_amount(an.median_spend(df), sym),       icon="📐", color="#8B5CF6")

    section_divider()

    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("#### 🔝 Top 10 Expenses")
        top_exp = an.top_merchants(df, 10)
        if not top_exp.empty:
            top_exp["total"] = top_exp["total"].map(lambda x: f"{sym}{x:,.0f}")
            st.dataframe(
                top_exp[["description", "total", "count"]].rename(
                    columns={"description": "Merchant", "total": "Total", "count": "Count"}
                ),
                width="stretch", hide_index=True,
            )

    with col_right:
        st.markdown("#### 💰 Top 10 Income Sources")
        top_inc = an.top_income_sources(df, 10)
        if not top_inc.empty:
            top_inc["total"] = top_inc["total"].map(lambda x: f"{sym}{x:,.0f}")
            st.dataframe(
                top_inc[["description", "total", "count"]].rename(
                    columns={"description": "Source", "total": "Total", "count": "Count"}
                ),
                width="stretch", hide_index=True,
            )

    section_divider()

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("#### 📊 Spending by Category")
        cat_spend = an.spending_by_category(df)
        st.plotly_chart(dsh.chart_category_pie(cat_spend), width="stretch")
    with col_b:
        st.markdown("#### 📈 Monthly Trend")
        monthly = an.monthly_income_expense(df)
        st.plotly_chart(dsh.chart_monthly_income_expense(monthly), width="stretch")

    section_divider("Yearly View")
    yearly = an.yearly_expense(df)
    st.plotly_chart(dsh.chart_yearly_expense(yearly), width="stretch")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Recurring Payments
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[1]:
    st.markdown("### 🔁 Recurring Payments")
    st.caption("Transactions with the same merchant, similar amounts, appearing multiple times.")

    min_occ = st.slider("Minimum occurrences", 2, 12, 2, key="recurring_occ")
    tol = st.slider("Amount tolerance (CV)", 0.0, 0.5, 0.1, 0.05, key="recurring_tol")

    recurring = an.detect_recurring_payments(df, min_occurrences=min_occ, amount_tolerance=tol)
    if recurring.empty:
        empty_state("No recurring payments detected with current settings.", "🔁")
    else:
        total_recurring = recurring["total"].sum()
        c1, c2, c3 = st.columns(3)
        c1.metric("Recurring Merchants", len(recurring))
        c2.metric("Total Spent",         f"{sym}{total_recurring:,.0f}")
        c3.metric("Avg per Merchant",    f"{sym}{total_recurring / max(len(recurring), 1):,.0f}")

        section_divider()
        recurring_display = recurring.copy()
        for col in ["total", "avg_amount", "std_amount"]:
            if col in recurring_display.columns:
                recurring_display[col] = recurring_display[col].map(lambda x: f"{sym}{x:,.0f}")
        recurring_display["first_date"] = pd.to_datetime(
            recurring["first_date"], errors="coerce"
        ).dt.strftime("%d %b %Y")
        recurring_display["last_date"] = pd.to_datetime(
            recurring["last_date"], errors="coerce"
        ).dt.strftime("%d %b %Y")

        st.dataframe(
            recurring_display.rename(columns={
                "description": "Merchant",
                "count":       "Occurrences",
                "total":       "Total Spent",
                "avg_amount":  "Avg Amount",
                "first_date":  "First Seen",
                "last_date":   "Last Seen",
            })[["Merchant", "Occurrences", "Total Spent", "Avg Amount", "First Seen", "Last Seen"]],
            width="stretch", hide_index=True,
        )

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Salary Detection
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[2]:
    st.markdown("### 💼 Salary Detection")

    min_sal = st.number_input(
        "Minimum amount to consider as salary",
        value=float(settings.salary_min_amount),
        min_value=0.0, step=1000.0,
    )
    salary_df = an.detect_salary(df, min_amount=min_sal)

    if salary_df.empty:
        empty_state("No salary credits detected. Adjust the minimum amount.", "💼")
    else:
        total_salary = salary_df["amount"].sum()
        c1, c2, c3 = st.columns(3)
        c1.metric("Credits Detected", len(salary_df))
        c2.metric("Total Amount",     f"{sym}{total_salary:,.0f}")
        c3.metric("Average",          f"{sym}{total_salary / max(len(salary_df), 1):,.0f}")

        display = salary_df.copy()
        display["date"] = pd.to_datetime(display["date"], errors="coerce").dt.strftime("%d %b %Y")
        display["amount"] = display["amount"].map(lambda x: f"{sym}{x:,.0f}")
        st.dataframe(display, width="stretch", hide_index=True)

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — Subscriptions
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[3]:
    st.markdown("### 📱 Subscription Tracker")
    subs = an.detect_subscriptions(df)

    if subs.empty:
        empty_state("No subscriptions detected.", "📱")
    else:
        total_subs = subs["total"].sum()
        c1, c2, c3 = st.columns(3)
        c1.metric("Subscriptions",  len(subs))
        c2.metric("Total Spent",    f"{sym}{total_subs:,.0f}")
        c3.metric("Monthly Est.",   f"{sym}{total_subs / max(df['month_name'].nunique(), 1):,.0f}")

        section_divider()
        subs_display = subs.copy()
        for col in ["total", "avg_amount"]:
            subs_display[col] = subs_display[col].map(lambda x: f"{sym}{x:,.0f}")
        subs_display["last_date"] = pd.to_datetime(
            subs["last_date"], errors="coerce"
        ).dt.strftime("%d %b %Y")

        st.dataframe(
            subs_display.rename(columns={
                "description": "Service",
                "count":       "Payments",
                "total":       "Total Paid",
                "avg_amount":  "Per Payment",
                "last_date":   "Last Payment",
            }),
            width="stretch", hide_index=True,
        )

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 5 — ATM & UPI
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[4]:
    col_upi, col_atm = st.columns(2)

    with col_upi:
        st.markdown("### 📱 UPI Summary")
        upi = an.upi_summary(df)
        if upi:
            c1, c2, c3 = st.columns(3)
            c1.metric("UPI Transactions", upi.get("count", 0))
            c2.metric("Total Sent",        f"{sym}{upi.get('total_sent', 0):,.0f}")
            c3.metric("Total Received",    f"{sym}{upi.get('total_received', 0):,.0f}")

            st.markdown("**Top UPI Merchants**")
            for merchant, amount in list(upi.get("top_merchants", {}).items())[:5]:
                st.markdown(f"- `{merchant[:50]}` — **{sym}{amount:,.0f}**")
        else:
            st.info("No UPI transactions found.")

    with col_atm:
        st.markdown("### 🏧 ATM Summary")
        atm = an.atm_summary(df)
        if atm and atm.get("count", 0) > 0:
            c1, c2, c3 = st.columns(3)
            c1.metric("ATM Withdrawals",   atm.get("count", 0))
            c2.metric("Total Withdrawn",   f"{sym}{atm.get('total', 0):,.0f}")
            c3.metric("Avg per Withdrawal",f"{sym}{atm.get('avg_per_txn', 0):,.0f}")
        else:
            st.info("No ATM transactions found.")

    section_divider()
    st.markdown("### 💵 Cash Withdrawal Summary")
    cash = an.cash_withdrawal_summary(df)
    if cash and cash.get("count", 0) > 0:
        c1, c2, c3 = st.columns(3)
        c1.metric("Cash Withdrawals",  cash.get("count", 0))
        c2.metric("Total",             f"{sym}{cash.get('total', 0):,.0f}")
        c3.metric("Average",           f"{sym}{cash.get('avg', 0):,.0f}")

        if isinstance(cash.get("monthly"), pd.DataFrame) and not cash["monthly"].empty:
            cash_monthly = cash["monthly"]
            fig_cash = dsh.chart_daily_spending(
                cash_monthly.rename(columns={"month_name": "date"})
            )
            st.plotly_chart(fig_cash, width="stretch")
    else:
        st.info("No cash withdrawals detected.")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 6 — Anomalies
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[5]:
    st.markdown("### ⚠️ Anomaly Detection")

    col_hvt, col_dup = st.columns(2)

    with col_hvt:
        st.markdown("#### 💰 High Value Transactions")
        hvt_threshold = st.number_input(
            "Threshold", value=float(settings.high_value_threshold),
            min_value=0.0, step=5000.0, key="hvt_thresh",
        )
        hvt = an.high_value_transactions(df, threshold=hvt_threshold)
        if hvt.empty:
            st.info(f"No transactions above {sym}{hvt_threshold:,.0f}")
        else:
            st.caption(f"{len(hvt)} high-value transactions found")
            display = hvt[["date", "description", "withdrawal", "deposit", "bank_name"]].copy()
            display["date"] = display["date"].dt.strftime("%d %b %Y")
            for col in ["withdrawal", "deposit"]:
                display[col] = display[col].map(lambda x: f"{sym}{x:,.0f}" if x > 0 else "")
            st.dataframe(display.head(50), width="stretch", hide_index=True)

    with col_dup:
        st.markdown("#### 🔂 Duplicate Transactions")
        dupes = an.detect_duplicate_transactions(df)
        if dupes.empty:
            st.success("✅ No duplicate transactions detected.")
        else:
            st.warning(f"⚠️ {len(dupes)} potential duplicates found.")
            display = dupes[["date", "description", "withdrawal", "deposit"]].copy()
            display["date"] = display["date"].dt.strftime("%d %b %Y")
            for col in ["withdrawal", "deposit"]:
                display[col] = display[col].map(lambda x: f"{sym}{x:,.0f}" if x > 0 else "")
            st.dataframe(display.head(50), width="stretch", hide_index=True)

    section_divider()
    st.markdown("#### 📵 Inactive Months")
    inactive = an.inactive_months(df)
    if inactive:
        st.warning(f"No transactions in: **{', '.join(inactive)}**")
    else:
        st.success("✅ No inactive months detected.")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 7 — Patterns
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[6]:
    st.markdown("### 📅 Spending Patterns")

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        st.markdown("#### 📆 By Weekday")
        weekday = an.spending_by_weekday(df)
        st.plotly_chart(dsh.chart_weekday_spending(weekday), width="stretch")

        st.markdown("#### 🗓️ Weekly Spending")
        weekly = an.weekly_spending(df)
        st.plotly_chart(dsh.chart_weekly_spending(weekly), width="stretch")

    with col_p2:
        st.markdown("#### 🌡️ Spending Heatmap")
        pivot = an.spending_heatmap_data(df)
        st.plotly_chart(dsh.chart_spending_heatmap(pivot), width="stretch")

        st.markdown("#### 💹 Cashflow")
        trend = an.monthly_trend(df)
        st.plotly_chart(dsh.chart_cashflow(trend), width="stretch")
