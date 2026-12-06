"""pages/10_Yearly_Flow.py — Financial-year summary with chart and totals only."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import streamlit as st

from core import analytics as an
from core import dashboard as dsh
from core.database import get_db
from utils.ui_helpers import apply_global_styles, empty_state, format_inr, page_header

st.set_page_config(page_title="Yearly Flow — SIP", page_icon="📆", layout="wide")
apply_global_styles()

db = get_db()
page_header("Yearly Flow", "Financial-year income, expenses, investments and returns", "📆")

transactions = db.get_transactions(limit=200_000)
if not transactions:
    empty_state("No transactions found. Upload bank statements first.", "📭")
    st.stop()

yearly = an.yearly_flow(an.prepare_df(transactions))
if yearly.empty:
    empty_state("No dated transactions available for yearly flow.", "📭")
    st.stop()

st.plotly_chart(dsh.chart_yearly_flow(yearly), width="stretch")
st.markdown("### Year-wise Breakdown")

table = yearly.rename(columns={
    "financial_year": "Financial Year",
    "income": "Income",
    "expense": "Expense",
    "invested": "Invested",
    "investment_return": "Investment Return",
    "net_savings": "Net Savings",
    "transactions": "Transactions",
})
total = {
    "Financial Year": "Total",
    "Income": yearly["income"].sum(),
    "Expense": yearly["expense"].sum(),
    "Invested": yearly["invested"].sum(),
    "Investment Return": yearly["investment_return"].sum(),
    "Net Savings": yearly["net_savings"].sum(),
    "Transactions": int(yearly["transactions"].sum()),
}
table = pd.concat([table, pd.DataFrame([total])], ignore_index=True)

for column in ["Income", "Expense", "Invested", "Investment Return", "Net Savings"]:
    table[column] = table[column].map(format_inr)
table["Transactions"] = table["Transactions"].map(lambda count: f"{int(count):,}")

st.dataframe(table, width="stretch", hide_index=True)
