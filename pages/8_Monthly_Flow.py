"""
pages/8_Monthly_Flow.py — Month-wise Income / Expense / Investment flow.

Features:
  • Financial Year selector  (current financial year by default)
  • Month selector           (All | Apr … Mar)
  • Grouped bar chart        (Income · Expense · Invested · Investment Return)
  • 4-column transaction list filtered by selected FY + month
    – Left  : Incoming (credits)
    – Middle: Expense  (debits, non-investment)
    – Right : Investment and investment returns
  • Click any transaction to expand and reclassify its category
"""

import io
import sys, os
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import analytics as an
from core.config import settings
from core.database import get_db
from utils.ui_helpers import (
    apply_global_styles,
    empty_state,
    format_inr,
    page_header,
    section_divider,
)

st.set_page_config(
    page_title="Monthly Flow — SIP",
    page_icon="📅",
    layout="wide",
)

# ── Styles ────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }

.stButton > button {
    background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
    color: white !important; border: none !important;
    border-radius: 10px !important; font-weight: 600 !important;
    transition: all 0.2s !important;
}
.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 20px rgba(99,102,241,0.4) !important;
}

/* Column cards */
.col-card {
    background: linear-gradient(135deg,#1A1A2E,#0F0F1A);
    border-radius: 14px;
    border: 1px solid #1E293B;
    padding: 0.75rem 0.85rem 1rem;
    margin-bottom: 0.5rem;
}
.col-header-income    { color: #10B981; font-weight: 700; font-size: 0.95rem; }
.col-header-expense   { color: #EF4444; font-weight: 700; font-size: 0.95rem; }
.col-header-invest    { color: #EC4899; font-weight: 700; font-size: 0.95rem; }
.col-header-return    { color: #34D399; font-weight: 700; font-size: 0.95rem; }

/* Txn row */
.txn-row {
    background: #0F0F1A;
    border: 1px solid #1E293B;
    border-radius: 10px;
    padding: 0.5rem 0.7rem;
    margin-bottom: 0.4rem;
    transition: border-color 0.2s;
}
.txn-row:hover { border-color: #6366F1; }
.txn-desc  { color: #E2E8F0; font-size: 0.82rem; font-weight: 500;
             white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.txn-date  { color: #64748B; font-size: 0.72rem; }
.txn-amt-income  { color: #10B981; font-weight: 700; font-size: 0.88rem; }
.txn-amt-expense { color: #EF4444; font-weight: 700; font-size: 0.88rem; }
.txn-amt-invest  { color: #EC4899; font-weight: 700; font-size: 0.88rem; }
.txn-amt-return  { color: #34D399; font-weight: 700; font-size: 0.88rem; }

.summary-chip {
    display: inline-block;
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    margin-bottom: 0.5rem;
}
</style>
""", unsafe_allow_html=True)
apply_global_styles()

# ── DB & data ─────────────────────────────────────────────────────────────────
db = get_db()
page_header("Monthly Flow", "Month-wise income, expense & investment breakdown", "📅")

@st.cache_data(ttl=120, show_spinner=False)
def load_all():
    return db.get_transactions(limit=200_000)

raw = load_all()
if not raw:
    empty_state("No transactions found. Upload bank statements first.", "📭")
    st.stop()

df_all = an.prepare_df(raw)
latest_balances = db.get_latest_bank_balances()
combined_balance = sum(row["balance"] for row in latest_balances)
st.metric("Current bank balance", format_inr(combined_balance))
if latest_balances:
    latest_dates = sorted({row["date"] for row in latest_balances})
    st.caption(
        "Combined latest statement balances across all banks. "
        f"Statement dates: {', '.join(latest_dates)}."
    )

# ── FY helpers ────────────────────────────────────────────────────────────────
today = date.today()
current_fy_start = today.year if today.month >= 4 else today.year - 1
transaction_fy_starts = (
    df_all["date"].dt.year - (df_all["date"].dt.month < 4).astype(int)
).tolist()
first_fy_start = min(transaction_fy_starts + [current_fy_start])
last_fy_start = max(transaction_fy_starts + [current_fy_start])
FY_OPTIONS = {"All": None}
for year_start in range(first_fy_start, last_fy_start + 1):
    FY_OPTIONS[f"FY {year_start}-{str(year_start + 1)[-2:]}"] = (
        year_start,
        year_start + 1,
    )

FY_MONTHS = ["April", "May", "June", "July", "August", "September",
             "October", "November", "December", "January", "February", "March"]
FY_MONTH_NUMS = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]   # calendar month numbers


def fy_label(year_start: int, month_num: int) -> str:
    """Return short label like 'Apr 2024' for a calendar month in a FY."""
    cal_year = year_start if month_num >= 4 else year_start + 1
    return pd.Timestamp(year=cal_year, month=month_num, day=1).strftime("%b %Y")


def filter_by_fy(df: pd.DataFrame, fy_start: int | None, fy_end: int | None) -> pd.DataFrame:
    """Return rows for a selected FY, or all rows when FY is set to All."""
    if fy_start is None or fy_end is None:
        return df.copy()
    start = pd.Timestamp(year=fy_start, month=4, day=1)
    end = pd.Timestamp(year=fy_end, month=4, day=1)
    return df[(df["date"] >= start) & (df["date"] < end)].copy()


def month_year_label(period_value) -> str:
    """Format a month period as Jan-24."""
    return pd.Period(period_value, freq="M").strftime("%b-%y")


def classify_row(row) -> str:
    """Return the flow column for a single transaction row."""
    cat = str(row.get("category_name", "") or "").strip().upper()
    is_invest = cat in ("FD", "SIP", "INVESTMENT")
    if cat == "INVESTMENT RETURN" and row.get("deposit", 0) > 0:
        return "return"
    if row.get("deposit", 0) > 0:
        return "income"
    if is_invest:
        return "invest"
    return "expense"


# ── Sidebar filters ───────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 📅 Financial Year")
    current_fy_label = f"FY {current_fy_start}-{str(current_fy_start + 1)[-2:]}"
    selected_fy_label = st.selectbox(
        "Select FY",
        options=list(FY_OPTIONS.keys()),
        index=list(FY_OPTIONS).index(current_fy_label),
        key="mf_fy",
    )
    is_all_fy = selected_fy_label == "All"
    fy_start, fy_end = FY_OPTIONS[selected_fy_label] if not is_all_fy else (None, None)

    st.markdown("### 📆 Month")
    month_options = ["All"] + FY_MONTHS
    selected_month = st.selectbox(
        "Select Month",
        options=month_options,
        index=0,
        key="mf_month",
    )

    st.markdown("---")
    if st.button("🔄 Refresh Data", width="stretch", key="mf_refresh"):
        st.cache_data.clear()
        st.rerun()

# ── Filter data for selected FY ───────────────────────────────────────────────
df_fy = filter_by_fy(df_all, fy_start, fy_end)

if df_fy.empty:
    empty_state(f"No transactions found for {selected_fy_label}.", "📭")
    st.stop()

# ── Build monthly chart data ──────────────────────────────────────────────────
if is_all_fy:
    chart_rows = []
    for period, sub in df_fy.assign(period=df_fy["date"].dt.to_period("M")).groupby("period"):
        inv_mask = an.get_investment_mask(sub)
        return_mask = an.get_investment_return_mask(sub)
        chart_rows.append({
            "period": period,
            "month_label": month_year_label(period),
            "income": float(sub.loc[~return_mask, "deposit"].sum()),
            "expense": float(sub[~inv_mask]["withdrawal"].sum()),
            "invested": float(sub[inv_mask]["withdrawal"].sum()),
            "investment_return": float(sub.loc[return_mask, "deposit"].sum()),
        })
    chart_df = pd.DataFrame(chart_rows).sort_values("period").drop(columns=["period"])
else:
    rows_chart = []
    for m_name, m_num in zip(FY_MONTHS, FY_MONTH_NUMS):
        cal_year = fy_start if m_num >= 4 else fy_end
        mask = (df_fy["date"].dt.month == m_num) & (df_fy["date"].dt.year == cal_year)
        sub = df_fy[mask]

        inv_mask = an.get_investment_mask(sub)
        return_mask = an.get_investment_return_mask(sub)
        income = float(sub.loc[~return_mask, "deposit"].sum())
        expense = float(sub[~inv_mask]["withdrawal"].sum())
        invested = float(sub[inv_mask]["withdrawal"].sum())
        investment_return = float(sub.loc[return_mask, "deposit"].sum())

        rows_chart.append({
            "month_label": m_name,
            "income":      income,
            "expense":     expense,
            "invested":    invested,
            "investment_return": investment_return,
        })
    chart_df = pd.DataFrame(rows_chart)

# ── Plotly grouped bar chart ──────────────────────────────────────────────────
fig = go.Figure()

fig.add_trace(go.Bar(
    name="Income",
    x=chart_df["month_label"],
    y=chart_df["income"],
    marker_color="#10B981",
    hovertemplate="<b>%{x}</b><br>Income: ₹%{y:,.0f}<extra></extra>",
))
fig.add_trace(go.Bar(
    name="Expense",
    x=chart_df["month_label"],
    y=chart_df["expense"],
    marker_color="#EF4444",
    hovertemplate="<b>%{x}</b><br>Expense: ₹%{y:,.0f}<extra></extra>",
))
fig.add_trace(go.Bar(
    name="Invested",
    x=chart_df["month_label"],
    y=chart_df["invested"],
    marker_color="#EC4899",
    hovertemplate="<b>%{x}</b><br>Invested: ₹%{y:,.0f}<extra></extra>",
))
fig.add_trace(go.Bar(
    name="Investment Return",
    x=chart_df["month_label"],
    y=chart_df["investment_return"],
    marker_color="#34D399",
    hovertemplate="<b>%{x}</b><br>Investment Return: ₹%{y:,.0f}<extra></extra>",
))

fig.update_layout(
    title=dict(
        text=f"Monthly Income, Expense & Investment Flow — {selected_fy_label}",
        font=dict(color="#E2E8F0", size=16),
    ),
    barmode="group",
    bargap=0.18,
    bargroupgap=0.04,
    plot_bgcolor="#0D0D1A",
    paper_bgcolor="#0D0D1A",
    font=dict(family="Inter", color="#94A3B8"),
    xaxis=dict(
        title="Month",
        gridcolor="#1E293B",
        tickfont=dict(size=12, color="#CBD5E1"),
    ),
    yaxis=dict(
        title="Amount (₹)",
        gridcolor="#1E293B",
        tickfont=dict(size=11),
        tickformat=",.0f",
    ),
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1,
        font=dict(size=12),
        bgcolor="rgba(0,0,0,0)",
    ),
    margin=dict(t=60, b=40, l=60, r=20),
    height=400,
)

st.plotly_chart(fig, width="stretch")

# ── KPI summary chips ─────────────────────────────────────────────────────────
total_income   = chart_df["income"].sum()
total_expense  = chart_df["expense"].sum()
total_invested = chart_df["invested"].sum()
total_returns  = chart_df["investment_return"].sum()
net            = total_income + total_returns - total_expense - total_invested

k1, k2, k3, k4, k5 = st.columns(5)
k1.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#10B981;font-size:0.78rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Income</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(total_income)}</div>
</div>""", unsafe_allow_html=True)
k2.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#EF4444;font-size:0.78rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Expense</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(total_expense)}</div>
</div>""", unsafe_allow_html=True)
k3.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#EC4899;font-size:0.78rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Invested</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(total_invested)}</div>
</div>""", unsafe_allow_html=True)
k4.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#34D399;font-size:0.78rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Investment Returns</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(total_returns)}</div>
</div>""", unsafe_allow_html=True)
k5.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#6366F1;font-size:0.78rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Net Savings</div>
  <div style="color:{'#10B981' if net >= 0 else '#EF4444'};font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(net)}</div>
</div>""", unsafe_allow_html=True)

section_divider()

# ── Filter transactions for selected month ────────────────────────────────────
if selected_month == "All":
    df_view = df_fy.copy()
    month_title = f"All months — {selected_fy_label}"
else:
    m_idx   = FY_MONTHS.index(selected_month)
    m_num   = FY_MONTH_NUMS[m_idx]
    if is_all_fy:
        mask = (df_fy["date"].dt.month == m_num)
        df_view = df_fy[mask].copy()
        month_title = f"{selected_month} (All FYs)"
    else:
        cal_year = fy_start if m_num >= 4 else fy_end
        mask    = (df_fy["date"].dt.month == m_num) & (df_fy["date"].dt.year == cal_year)
        df_view = df_fy[mask].copy()
        month_title = f"{selected_month} {cal_year}"

st.markdown(f"### 📋 Transactions — {month_title}")

if df_view.empty:
    empty_state(f"No transactions found for {month_title}.", "🔍")
    st.stop()

# Classify each row
df_view["_class"] = df_view.apply(classify_row, axis=1)

# Sort by highest-value first (descending amount)
df_income = df_view[df_view["_class"] == "income"].sort_values("deposit", ascending=False)
df_expense = df_view[df_view["_class"] == "expense"].sort_values("withdrawal", ascending=False)
df_invest = df_view[df_view["_class"] == "invest"].sort_values("withdrawal", ascending=False)
df_returns = df_view[df_view["_class"] == "return"].sort_values("deposit", ascending=False)

# ── Load categories for reclassification ─────────────────────────────────────
cats     = db.get_categories()
cat_map  = {c["name"]: c["id"] for c in cats}
cat_list = sorted(cat_map.keys())


def _render_remark_editor(row: pd.Series) -> None:
    txn_id = int(row["id"])
    remark = st.text_input(
        "Remark",
        value=str(row.get("notes") or ""),
        placeholder="Add a short remark",
        key=f"mf_remark_{txn_id}",
    )
    if st.button("Save remark", key=f"mf_remark_save_{txn_id}", width="stretch"):
        db.update_transaction_notes(txn_id, remark)
        st.success("Remark saved ✓")
        st.rerun()


def _txn_card_html(row, amt_class: str) -> str:
    desc = str(row.get("description", ""))
    desc_short = desc[:52] + "…" if len(desc) > 52 else desc
    date_str = pd.to_datetime(row["date"]).strftime("%d %b %Y") if row.get("date") else ""
    bank = str(row.get("bank_name", "") or "")
    cat  = str(row.get("category_name", "") or "")

    if amt_class in ("txn-amt-income", "txn-amt-return"):
        amt = f"+ ₹{float(row.get('deposit', 0)):,.0f}"
    elif amt_class == "txn-amt-invest":
        amt = f"- ₹{float(row.get('withdrawal', 0)):,.0f}"
    else:
        amt = f"- ₹{float(row.get('withdrawal', 0)):,.0f}"

    return f"""
    <div class="txn-row">
      <div class="txn-desc" title="{desc}">{desc_short}</div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:3px">
        <span class="txn-date">{date_str} · {bank} · {cat}</span>
        <span class="{amt_class}">{amt}</span>
      </div>
    </div>"""


# ── 4-column layout ───────────────────────────────────────────────────────────
col_in, col_ex, col_inv, col_returns = st.columns(4)

# ── INCOME column ─────────────────────────────────────────────────────────────
with col_in:
    st.markdown(
        f'<div class="col-header-income">💚 Income &nbsp;<span style="color:#64748B;font-weight:400;font-size:0.8rem">'
        f'({len(df_income)} txns · {format_inr(df_income["deposit"].sum())})</span></div>',
        unsafe_allow_html=True,
    )
    if df_income.empty:
        st.caption("No income transactions.")
    else:
        for _, row in df_income.iterrows():
            txn_id = int(row["id"])
            with st.expander(
                f"+ ₹{float(row.get('deposit',0)):,.0f}  ·  {str(row.get('description',''))[:40]}",
                expanded=False,
            ):
                st.markdown(
                    f"**Date:** {pd.to_datetime(row['date']).strftime('%d %b %Y')}  \n"
                    f"**Bank:** {row.get('bank_name','')}  \n"
                    f"**Category:** {row.get('category_name','')}  \n"
                    f"**Description:** {row.get('description','')}",
                )
                new_cat = st.selectbox(
                    "Reclassify →",
                    options=cat_list,
                    index=cat_list.index(row["category_name"]) if row.get("category_name") in cat_list else 0,
                    key=f"mf_in_cat_{txn_id}",
                )
                _render_remark_editor(row)
                if st.button("💾 Save", key=f"mf_in_save_{txn_id}", width="stretch"):
                    cat_id = cat_map[new_cat]
                    db.update_transaction_category(txn_id, cat_id)
                    st.cache_data.clear()
                    st.success("Saved ✓")
                    st.rerun()

# ── EXPENSE column ────────────────────────────────────────────────────────────
with col_ex:
    st.markdown(
        f'<div class="col-header-expense">🔴 Expense &nbsp;<span style="color:#64748B;font-weight:400;font-size:0.8rem">'
        f'({len(df_expense)} txns · {format_inr(df_expense["withdrawal"].sum())})</span></div>',
        unsafe_allow_html=True,
    )
    if df_expense.empty:
        st.caption("No expense transactions.")
    else:
        for _, row in df_expense.iterrows():
            txn_id = int(row["id"])
            with st.expander(
                f"- ₹{float(row.get('withdrawal',0)):,.0f}  ·  {str(row.get('description',''))[:40]}",
                expanded=False,
            ):
                st.markdown(
                    f"**Date:** {pd.to_datetime(row['date']).strftime('%d %b %Y')}  \n"
                    f"**Bank:** {row.get('bank_name','')}  \n"
                    f"**Category:** {row.get('category_name','')}  \n"
                    f"**Description:** {row.get('description','')}",
                )
                new_cat = st.selectbox(
                    "Reclassify →",
                    options=cat_list,
                    index=cat_list.index(row["category_name"]) if row.get("category_name") in cat_list else 0,
                    key=f"mf_ex_cat_{txn_id}",
                )
                _render_remark_editor(row)
                if st.button("💾 Save", key=f"mf_ex_save_{txn_id}", width="stretch"):
                    cat_id = cat_map[new_cat]
                    db.update_transaction_category(txn_id, cat_id)
                    # Also update transaction_type if moving to/from Investment
                    if new_cat.upper() in ("FD", "SIP", "INVESTMENT"):
                        db._execute(
                            "UPDATE transactions SET transaction_type='TRANSFER', updated_at=? WHERE id=?",
                            (db._now(), txn_id),
                        )
                    st.cache_data.clear()
                    st.success("Saved ✓")
                    st.rerun()

# ── INVESTMENT column ─────────────────────────────────────────────────────────
with col_inv:
    st.markdown(
        f'<div class="col-header-invest">💜 Investment &nbsp;<span style="color:#64748B;font-weight:400;font-size:0.8rem">'
        f'({len(df_invest)} txns · {format_inr(df_invest["withdrawal"].sum())})</span></div>',
        unsafe_allow_html=True,
    )
    if df_invest.empty:
        st.caption("No investment transactions.")
    else:
        for _, row in df_invest.iterrows():
            txn_id = int(row["id"])
            with st.expander(
                f"- ₹{float(row.get('withdrawal',0)):,.0f}  ·  {str(row.get('description',''))[:40]}",
                expanded=False,
            ):
                st.markdown(
                    f"**Date:** {pd.to_datetime(row['date']).strftime('%d %b %Y')}  \n"
                    f"**Bank:** {row.get('bank_name','')}  \n"
                    f"**Category:** {row.get('category_name','')}  \n"
                    f"**Description:** {row.get('description','')}",
                )
                new_cat = st.selectbox(
                    "Reclassify →",
                    options=cat_list,
                    index=cat_list.index(row["category_name"]) if row.get("category_name") in cat_list else 0,
                    key=f"mf_inv_cat_{txn_id}",
                )
                _render_remark_editor(row)
                if st.button("💾 Save", key=f"mf_inv_save_{txn_id}", width="stretch"):
                    cat_id = cat_map[new_cat]
                    db.update_transaction_category(txn_id, cat_id)
                    st.cache_data.clear()
                    st.success("Saved ✓")
                    st.rerun()

# ── INVESTMENT RETURN column ──────────────────────────────────────────────────
with col_returns:
    st.markdown(
        f'<div class="col-header-return">💹 Investment Return &nbsp;<span style="color:#64748B;font-weight:400;font-size:0.8rem">'
        f'({len(df_returns)} txns · {format_inr(df_returns["deposit"].sum())})</span></div>',
        unsafe_allow_html=True,
    )
    if df_returns.empty:
        st.caption("No investment return transactions.")
    else:
        for _, row in df_returns.iterrows():
            txn_id = int(row["id"])
            with st.expander(
                f"+ ₹{float(row.get('deposit', 0)):,.0f}  ·  {str(row.get('description', ''))[:40]}",
                expanded=False,
            ):
                st.markdown(
                    f"**Date:** {pd.to_datetime(row['date']).strftime('%d %b %Y')}  \n"
                    f"**Bank:** {row.get('bank_name', '')}  \n"
                    f"**Category:** {row.get('category_name', '')}  \n"
                    f"**Description:** {row.get('description', '')}",
                )
                new_cat = st.selectbox(
                    "Reclassify →",
                    options=cat_list,
                    index=cat_list.index(row["category_name"])
                    if row.get("category_name") in cat_list else 0,
                    key=f"mf_return_cat_{txn_id}",
                )
                _render_remark_editor(row)
                if st.button("💾 Save", key=f"mf_return_save_{txn_id}", width="stretch"):
                    db.update_transaction_category(txn_id, cat_map[new_cat])
                    st.cache_data.clear()
                    st.success("Saved ✓")
                    st.rerun()

# ── Month Stats (below transactions) ─────────────────────────────────────────
section_divider()

month_income   = float(df_income["deposit"].sum())    if not df_income.empty  else 0.0
month_expense  = float(df_expense["withdrawal"].sum()) if not df_expense.empty else 0.0
month_invested = float(df_invest["withdrawal"].sum())  if not df_invest.empty  else 0.0
month_returns  = float(df_returns["deposit"].sum()) if not df_returns.empty else 0.0
month_net      = month_income + month_returns - month_expense - month_invested
month_txns     = len(df_view)

st.markdown(f"### 📊 Stats — {month_title}")

ms1, ms2, ms3, ms4, ms5 = st.columns(5)
ms1.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#10B981;font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Income</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(month_income)}</div>
  <div style="color:#64748B;font-size:0.75rem;margin-top:3px">{len(df_income)} transactions</div>
</div>""", unsafe_allow_html=True)

ms2.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#EF4444;font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Expense</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(month_expense)}</div>
  <div style="color:#64748B;font-size:0.75rem;margin-top:3px">{len(df_expense)} transactions</div>
</div>""", unsafe_allow_html=True)

ms3.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#EC4899;font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Total Invested</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(month_invested)}</div>
  <div style="color:#64748B;font-size:0.75rem;margin-top:3px">{len(df_invest)} transactions</div>
</div>""", unsafe_allow_html=True)

ms4.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#34D399;font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Investment Returns</div>
  <div style="color:#E2E8F0;font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(month_returns)}</div>
  <div style="color:#64748B;font-size:0.75rem;margin-top:3px">{len(df_returns)} transactions</div>
</div>""", unsafe_allow_html=True)

ms5.markdown(f"""
<div class="col-card" style="text-align:center">
  <div style="color:#6366F1;font-size:0.75rem;font-weight:600;text-transform:uppercase;letter-spacing:1px">Net Savings</div>
  <div style="color:{'#10B981' if month_net >= 0 else '#EF4444'};font-size:1.4rem;font-weight:700;margin-top:4px">{format_inr(month_net)}</div>
  <div style="color:#64748B;font-size:0.75rem;margin-top:3px">{month_txns} total txns</div>
</div>""", unsafe_allow_html=True)

# ── Month-wise breakdown table for full FY ────────────────────────────────────
section_divider()
st.markdown(f"### 📆 Month-wise Breakdown — {selected_fy_label}")
st.caption("All 12 months of the financial year. Selected month is highlighted.")

mw_rows = []
if is_all_fy:
    grouped = df_fy.assign(period=df_fy["date"].dt.to_period("M")).groupby("period")
    for period, sub_m in grouped:
        inv_m = an.get_investment_mask(sub_m)
        return_m = an.get_investment_return_mask(sub_m)
        inc_m = float(sub_m.loc[~return_m, "deposit"].sum())
        exp_m = float(sub_m[~inv_m]["withdrawal"].sum())
        inv_amt_m = float(sub_m[inv_m]["withdrawal"].sum())
        return_amt_m = float(sub_m.loc[return_m, "deposit"].sum())
        mw_rows.append({
            "period": period,
            "Month": month_year_label(period),
            "inc": inc_m,
            "exp": exp_m,
            "inv": inv_amt_m,
            "returns": return_amt_m,
            "net": inc_m + return_amt_m - exp_m - inv_amt_m,
            "txns": len(sub_m),
        })
    mw_df = pd.DataFrame(mw_rows).sort_values("period").drop(columns=["period"])
else:
    for m_name, m_num in zip(FY_MONTHS, FY_MONTH_NUMS):
        cal_year = fy_start if m_num >= 4 else fy_end
        mask_m = (df_fy["date"].dt.month == m_num) & (df_fy["date"].dt.year == cal_year)
        sub_m = df_fy[mask_m]

        if sub_m.empty:
            mw_rows.append({
                "Month": m_name,
                "inc": 0.0,
                "exp": 0.0,
                "inv": 0.0,
                "returns": 0.0,
                "net": 0.0,
                "txns": 0,
            })
            continue

        inv_m = an.get_investment_mask(sub_m)
        return_m = an.get_investment_return_mask(sub_m)
        inc_m = float(sub_m.loc[~return_m, "deposit"].sum())
        exp_m = float(sub_m[~inv_m]["withdrawal"].sum())
        inv_amt_m = float(sub_m[inv_m]["withdrawal"].sum())
        return_amt_m = float(sub_m.loc[return_m, "deposit"].sum())
        mw_rows.append({
            "Month": m_name,
            "inc": inc_m,
            "exp": exp_m,
            "inv": inv_amt_m,
            "returns": return_amt_m,
            "net": inc_m + return_amt_m - exp_m - inv_amt_m,
            "txns": len(sub_m),
        })
    mw_df = pd.DataFrame(mw_rows)

export_df = mw_df.rename(columns={
    "inc": "Income",
    "exp": "Expense",
    "inv": "Invested",
    "returns": "Investment Return",
    "net": "Net Savings",
    "txns": "Transactions",
})
export_col1, export_col2 = st.columns([1, 1])
with export_col1:
    csv_buffer = export_df.to_csv(index=False)
    st.download_button(
        "📥 Download CSV",
        data=csv_buffer,
        file_name=f"monthly_breakdown_{selected_fy_label.lower().replace(' ', '_')}.csv",
        mime="text/csv",
        width="stretch",
    )
with export_col2:
    excel_buffer = io.BytesIO()
    with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False)
    excel_buffer.seek(0)
    st.download_button(
        "📊 Download Excel",
        data=excel_buffer.getvalue(),
        file_name=f"monthly_breakdown_{selected_fy_label.lower().replace(' ', '_')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )


def _fmt(v: float) -> str:
    return f"₹{v:,.0f}" if v >= 0 else f"-₹{abs(v):,.0f}"

def _nc(v: float) -> str:
    return "#10B981" if v >= 0 else "#EF4444"

hs = ("background:#1A1A2E;color:#94A3B8;font-size:0.78rem;font-weight:600;"
      "text-transform:uppercase;letter-spacing:0.5px;padding:0.6rem 0.75rem;"
      "border-bottom:1px solid #334155;")
cs = "padding:0.55rem 0.75rem;font-size:0.85rem;border-bottom:1px solid #1E293B;"
ts = ("padding:0.6rem 0.75rem;font-size:0.88rem;font-weight:700;"
      "border-top:2px solid #334155;background:#1A1A2E;")

rows_html = ""
for _, r in mw_df.iterrows():
    is_sel = (selected_month != "All" and r["Month"] == selected_month)
    bg     = "background:rgba(99,102,241,0.10);" if is_sel else ""
    fw     = "font-weight:700;" if is_sel else ""
    rows_html += f"""
    <tr style="{bg}">
      <td style="{cs}color:#CBD5E1;{fw}">{r['Month']}</td>
      <td style="{cs}color:#10B981;text-align:right">{_fmt(r['inc'])}</td>
      <td style="{cs}color:#EF4444;text-align:right">{_fmt(r['exp'])}</td>
      <td style="{cs}color:#EC4899;text-align:right">{_fmt(r['inv'])}</td>
      <td style="{cs}color:#34D399;text-align:right">{_fmt(r['returns'])}</td>
      <td style="{cs}color:{_nc(r['net'])};text-align:right;font-weight:600">{_fmt(r['net'])}</td>
      <td style="{cs}color:#64748B;text-align:right">{int(r['txns'])}</td>
    </tr>"""

tot_net = mw_df["net"].sum()
total_row = f"""
    <tr>
      <td style="{ts}color:#E2E8F0">📊 Total</td>
      <td style="{ts}color:#10B981;text-align:right">{_fmt(mw_df['inc'].sum())}</td>
      <td style="{ts}color:#EF4444;text-align:right">{_fmt(mw_df['exp'].sum())}</td>
      <td style="{ts}color:#EC4899;text-align:right">{_fmt(mw_df['inv'].sum())}</td>
      <td style="{ts}color:#34D399;text-align:right">{_fmt(mw_df['returns'].sum())}</td>
      <td style="{ts}color:{_nc(tot_net)};text-align:right">{_fmt(tot_net)}</td>
      <td style="{ts}color:#64748B;text-align:right">{int(mw_df['txns'].sum())}</td>
    </tr>"""

st.markdown(f"""
<div style="border-radius:14px;overflow:hidden;border:1px solid #1E293B;margin-top:0.5rem">
  <table style="width:100%;border-collapse:collapse;font-family:'Inter',sans-serif">
    <thead><tr>
      <th style="{hs}text-align:left">Month</th>
      <th style="{hs}text-align:right">💚 Income</th>
      <th style="{hs}text-align:right">🔴 Expense</th>
      <th style="{hs}text-align:right">💜 Invested</th>
      <th style="{hs}text-align:right">💹 Investment Return</th>
      <th style="{hs}text-align:right">🔄 Net Savings</th>
      <th style="{hs}text-align:right">Txns</th>
    </tr></thead>
    <tbody>{rows_html}{total_row}</tbody>
  </table>
</div>""", unsafe_allow_html=True)

# ── Footer ────────────────────────────────────────────────────────────────────
section_divider()
st.caption(
    "💡 **Tip:** Click any transaction to expand it and change its category. "
    "Moving a transaction to FD / SIP / Investment will shift it to the Investment column automatically; "
    "Investment Return credits are shown separately and included in net savings."
)
