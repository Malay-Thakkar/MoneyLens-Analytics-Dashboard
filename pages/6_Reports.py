"""
pages/6_Reports.py — Export reports: Excel, CSV, PDF with charts.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta

import streamlit as st
import pandas as pd

from core import analytics as an
from core import dashboard as dsh
from core.database import get_db
from core.export import export_csv, export_excel, export_pdf
from utils.ui_helpers import apply_global_styles, empty_state, page_header, section_divider

st.set_page_config(page_title="Reports — SIP", page_icon="📑", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }
.stButton > button {
    background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
    color: white !important; border: none !important;
    border-radius: 10px !important; font-weight: 600 !important;
}
</style>
""", unsafe_allow_html=True)
apply_global_styles()

db = get_db()
page_header("Reports", "Generate and download Excel, CSV, and PDF reports", "📑")

sym = st.session_state.get("currency_symbol", "₹")

# ─── Report options ───────────────────────────────────────────────────────────
with st.expander("🗓️ Date & Filter Options", expanded=True):
    col1, col2 = st.columns(2)
    with col1:
        date_from = st.date_input("From", value=date.today() - timedelta(days=365))
    with col2:
        date_to = st.date_input("To", value=date.today())

    banks = db._fetchall("SELECT code, name FROM banks")
    bank_options = {b["name"]: b["code"] for b in banks}
    selected_bank_names = st.multiselect(
        "Banks", options=list(bank_options.keys()), default=[]
    )
    selected_bank_codes = [bank_options[n] for n in selected_bank_names] if selected_bank_names else None

    cats = db.get_categories()
    cat_options = {c["name"]: c["id"] for c in cats}
    selected_cat_names = st.multiselect("Categories", options=list(cat_options.keys()), default=[])
    selected_cat_ids = [cat_options[n] for n in selected_cat_names] if selected_cat_names else None

    include_charts = st.checkbox("Include charts in report", value=True)

section_divider()

# ─── Report data and generation ────────────────────────────────────────────────
@st.cache_data(ttl=60, show_spinner=False)
def load_report_data(_date_from, _date_to, _bank_codes, _cat_ids):
    return db.get_transactions(
        bank_codes=_bank_codes,
        category_ids=_cat_ids,
        date_from=str(_date_from),
        date_to=str(_date_to),
        limit=100_000,
    )

# ─── Build charts for reports ─────────────────────────────────────────────────
def build_report_figures(df: pd.DataFrame):
    """Build all chart figures for inclusion in reports."""
    monthly = an.monthly_income_expense(df)
    trend = an.monthly_trend(df)
    return {
        "Monthly Income vs Expense": dsh.chart_monthly_income_expense(monthly),
        "Category Breakdown": dsh.chart_category_pie(an.spending_by_category(df)),
        "Monthly Cashflow": dsh.chart_cashflow(trend),
        "Daily Spending": dsh.chart_daily_spending(an.daily_spending(df)),
        "Top Merchants": dsh.chart_top_merchants(an.top_merchants(df, 10)),
    }


report_signature = (
    str(date_from),
    str(date_to),
    tuple(selected_bank_codes or ()),
    tuple(selected_cat_ids or ()),
    include_charts,
)

if st.button("⚙️ Generate Report", type="primary", width="stretch", key="generate_report"):
    with st.spinner("Generating reports…"):
        txns = load_report_data(
            date_from,
            date_to,
            selected_bank_codes,
            selected_cat_ids,
        )
        if not txns:
            st.session_state["generated_report"] = {
                "signature": report_signature,
                "error": "No transactions for the selected filters.",
            }
        else:
            df = an.prepare_df(txns)
            figures = build_report_figures(df) if include_charts else None
            report_name = f"statement_report_{date_from}_{date_to}"
            st.session_state["generated_report"] = {
                "signature": report_signature,
                "transactions": txns,
                "csv": export_csv(txns),
                "excel": export_excel(txns, figures=figures),
                "pdf": export_pdf(
                    txns,
                    figures=figures,
                    title=f"Statement Report: {date_from} → {date_to}",
                ),
                "report_name": report_name,
            }

report = st.session_state.get("generated_report")
if not report or report.get("signature") != report_signature:
    st.info("Choose your filters, then click **Generate Report** to create downloads and a preview.")
elif report.get("error"):
    empty_state(report["error"], "📭")
else:
    txns = report["transactions"]
    df = an.prepare_df(txns)

    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("📋 Transactions", f"{len(txns):,}")
    col_b.metric("💰 Total Credits", f"{sym}{df['deposit'].sum():,.0f}")
    col_c.metric("💸 Total Debits", f"{sym}{df['withdrawal'].sum():,.0f}")
    col_d.metric("📅 Date Range", f"{str(date_from)} → {str(date_to)}")

    section_divider()
    st.markdown("### 📥 Download Report")

    col_csv, col_xlsx, col_pdf = st.columns(3)
    with col_csv:
        st.markdown("""
        <div style="background:#1A1A2E;border:1px solid #1E293B;border-radius:12px;padding:1rem;text-align:center;margin-bottom:0.5rem;">
            <div style="font-size:2rem;">📄</div>
            <div style="color:#E2E8F0;font-weight:600;">CSV Export</div>
            <div style="color:#64748B;font-size:0.8rem;">Plain data, all transactions</div>
        </div>
        """, unsafe_allow_html=True)
        st.download_button(
            "⬇️ Download CSV",
            data=report["csv"],
            file_name=f"{report['report_name']}.csv",
            mime="text/csv",
            width="stretch",
        )

    with col_xlsx:
        st.markdown("""
        <div style="background:#1A1A2E;border:1px solid #1E293B;border-radius:12px;padding:1rem;text-align:center;margin-bottom:0.5rem;">
            <div style="font-size:2rem;">📊</div>
            <div style="color:#E2E8F0;font-weight:600;">Excel Export</div>
            <div style="color:#64748B;font-size:0.8rem;">Multi-sheet with category summary</div>
        </div>
        """, unsafe_allow_html=True)
        st.download_button(
            "⬇️ Download Excel",
            data=report["excel"],
            file_name=f"{report['report_name']}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )

    with col_pdf:
        st.markdown("""
        <div style="background:#1A1A2E;border:1px solid #1E293B;border-radius:12px;padding:1rem;text-align:center;margin-bottom:0.5rem;">
            <div style="font-size:2rem;">📑</div>
            <div style="color:#E2E8F0;font-weight:600;">PDF Report</div>
            <div style="color:#64748B;font-size:0.8rem;">Charts + summary + transactions</div>
        </div>
        """, unsafe_allow_html=True)
        st.download_button(
            "⬇️ Download PDF",
            data=report["pdf"],
            file_name=f"{report['report_name']}.pdf",
            mime="application/pdf",
            width="stretch",
        )

    section_divider()
    st.markdown("### 👁️ Data Preview (first 100 rows)")
    preview = df.head(100).copy()
    preview["date"] = preview["date"].dt.strftime("%d %b %Y")
    for column in ["withdrawal", "deposit", "balance"]:
        if column in preview.columns:
            preview[column] = preview[column].map(
                lambda value: f"{sym}{value:,.0f}" if value > 0 else ""
            )

    display_cols = [
        "date", "description", "withdrawal", "deposit", "balance",
        "category_name", "bank_name", "notes",
    ]
    display_cols = [column for column in display_cols if column in preview.columns]
    st.dataframe(
        preview[display_cols].rename(columns={"notes": "Remark"}),
        width="stretch",
        hide_index=True,
    )
