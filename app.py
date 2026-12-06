"""
app.py — Streamlit entrypoint for Statement Intelligence Platform.
Initializes DB, sets global page config, and renders the home/landing page.
"""

import sys
import os

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(__file__))

import streamlit as st
import pandas as pd
from core.database import get_db
from core.config import settings
from utils.ui_helpers import apply_global_styles, format_inr, init_session_state

# ─── Page config (MUST be first Streamlit call) ───────────────────────────────
st.set_page_config(
    page_title=settings.app_name,
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get help":      None,
        "Report a bug":  None,
        "About":         f"**{settings.app_name}** v{settings.app_version}",
    },
)

apply_global_styles()

# ─── DB Initialization ────────────────────────────────────────────────────────
@st.cache_resource
def _init_db():
    db = get_db()
    return db

db = _init_db()

with st.sidebar:
    st.markdown("### 🧪 Demo Data")
    st.caption("This demo dataset is shared by all visitors.")
    if st.button("Reset demo data", width="stretch", key="reset_demo_data"):
        st.session_state["show_demo_reset_confirmation"] = True

    if st.session_state.get("show_demo_reset_confirmation"):
        st.warning("Reset all transactions to the built-in synthetic sample data?")
        confirm_col, cancel_col = st.columns(2)
        if confirm_col.button("Confirm", key="confirm_demo_reset"):
            count = db.reset_demo_data()
            del st.session_state["show_demo_reset_confirmation"]
            st.success(f"Restored {count:,} synthetic transactions.")
            st.rerun()
        if cancel_col.button("Cancel", key="cancel_demo_reset"):
            del st.session_state["show_demo_reset_confirmation"]
            st.rerun()

# ─── Session state defaults ───────────────────────────────────────────────────
init_session_state({
    "currency_symbol":  db.get_setting("currency_symbol", "₹"),
    "date_format":      db.get_setting("date_format", "%d %b %Y"),
    "fuzzy_threshold":  int(db.get_setting("fuzzy_threshold", "80")),
    "theme":            db.get_setting("theme", "dark"),
})

# ─── Landing page ─────────────────────────────────────────────────────────────
st.markdown("""
<div style="padding:1.25rem 0 1rem;border-bottom:1px solid #293548;margin-bottom:1.25rem;">
    <h1 style="font-size:1.9rem;font-weight:650;color:#F1F5F9;margin:0;">
        Statement Intelligence Platform
    </h1>
    <p style="color:#9AA8BA;font-size:0.95rem;margin-top:0.35rem;">
        Your statements, transactions and account balances in one place.
    </p>
</div>
""", unsafe_allow_html=True)

# ─── Quick stats ──────────────────────────────────────────────────────────────
summary = db.get_transaction_summary()
docs = db.get_documents()
bank_balances = db.get_latest_bank_balances()
combined_balance = sum(row["balance"] for row in bank_balances)

col1, col2, col3, col4, col5 = st.columns(5)
sym = st.session_state.currency_symbol

with col1:
    st.metric("📄 Documents", len(docs))
with col2:
    st.metric("🔢 Transactions", f"{summary.get('total_count', 0):,}")
with col3:
    st.metric("Total deposits",
              f"{sym}{summary.get('total_deposits', 0):,.0f}")
with col4:
    st.metric("Total withdrawals",
              f"{sym}{summary.get('total_withdrawals', 0):,.0f}")
with col5:
    st.metric("Current bank balance", format_inr(combined_balance))

if bank_balances:
    st.markdown("#### Latest balance by bank")
    balance_table = pd.DataFrame([
        {
            "Bank": row["bank_name"],
            "Available balance": format_inr(row["balance"]),
            "Statement date": row["date"],
        }
        for row in bank_balances
    ])
    st.dataframe(balance_table, width="stretch", hide_index=True)

st.markdown("<br>", unsafe_allow_html=True)

# ─── Navigation cards ─────────────────────────────────────────────────────────
cols = st.columns(4)
nav_items = [
    ("📤 Upload",      "Upload bank statements (PDF)",  "pages/1_Upload.py"),
    ("📊 Dashboard",   "Interactive charts & KPIs",     "pages/2_Dashboard.py"),
    ("📋 Transactions","Browse & edit transactions",    "pages/3_Transactions.py"),
    ("🏷️ Categories",  "Manage categories & rules",     "pages/4_Categories.py"),
    ("🔬 Analytics",   "Deep-dive analytics",           "pages/5_Analytics.py"),
    ("📑 Reports",     "Export Excel / CSV / PDF",      "pages/6_Reports.py"),
    ("⚙️ Settings",    "Preferences & configuration",   "pages/7_Settings.py"),
    ("📅 Monthly Flow","Month-wise income & spending",  "pages/8_Monthly_Flow.py"),
    ("🧩 Bulk Rules",  "Apply a keyword to all matching entries", "pages/9_Bulk_Rules.py"),
    ("📆 Yearly Flow", "Year-wise income & investment summary", "pages/10_Yearly_Flow.py"),
]

for i, (title, desc, _) in enumerate(nav_items):
    with cols[i % 4]:
        st.markdown(f"""
        <div style="
            background:#151E2B;
            border:1px solid #293548;border-radius:8px;
            padding:1rem;margin-bottom:0.75rem;
        ">
            <div style="color:#F1F5F9;font-weight:600;font-size:0.95rem;">
                {' '.join(title.split()[1:])}
            </div>
            <div style="color:#9AA8BA;font-size:0.82rem;margin-top:5px;">{desc}</div>
        </div>
        """, unsafe_allow_html=True)

# ─── Getting started ──────────────────────────────────────────────────────────
if not docs:
    st.info(
        "👆 **Get started:** Navigate to **Upload** from the sidebar to import your first bank statement PDF.",
        icon="💡",
    )
else:
    recent = docs[:5]
    st.markdown("### 📂 Recent Uploads")
    for doc in recent:
        status_color = {"success": "🟢", "failed": "🔴", "processing": "🟡"}.get(doc["status"], "⚪")
        st.markdown(
            f"{status_color} **{doc['filename']}** — {doc.get('bank_name', doc['bank_code'])} "
            f"· {doc.get('row_count', 0):,} transactions "
            f"· {doc.get('created_at', '')[:10]}",
        )
