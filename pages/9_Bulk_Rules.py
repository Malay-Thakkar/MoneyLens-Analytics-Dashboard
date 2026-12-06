"""pages/9_Bulk_Rules.py — Selectively re-categorize keyword matches."""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import streamlit as st

from core.database import get_db
from utils.ui_helpers import apply_global_styles, empty_state, page_header

st.set_page_config(page_title="Bulk Rules — SIP", page_icon="🧩", layout="wide")
apply_global_styles()

db = get_db()
page_header(
    "Bulk Keyword Rules",
    "Review matching transactions and choose exactly which ones to update.",
    "🧩",
)

categories = db.get_categories()
if not categories:
    empty_state("Create at least one category before applying a bulk update.", "🏷️")
    st.stop()

category_options = {cat["name"]: cat["id"] for cat in categories}
col_keyword, col_match, col_category = st.columns([2, 1.2, 2])
with col_keyword:
    keyword = st.text_input("Keyword", placeholder="For example, ANGEL")
with col_match:
    match_type = st.selectbox("Match type", ["contains", "startswith", "endswith", "exact"])
with col_category:
    category_name = st.selectbox("Apply category", options=list(category_options))

if not keyword.strip():
    st.info("Enter a keyword to preview matching transactions.")
    st.stop()

normalized_keyword = keyword.strip().upper()
if match_type == "contains":
    pattern = f"%{normalized_keyword}%"
elif match_type == "startswith":
    pattern = f"{normalized_keyword}%"
elif match_type == "endswith":
    pattern = f"%{normalized_keyword}"
else:
    pattern = normalized_keyword

where_clause = (
    "UPPER(t.description) = ?"
    if match_type == "exact"
    else "UPPER(t.description) LIKE ?"
)
matches = db._fetchall(
    f"""
    SELECT t.id, t.date, t.description, t.withdrawal, t.deposit,
           COALESCE(c.name, 'Uncategorized') AS category_name
    FROM transactions AS t
    LEFT JOIN categories AS c ON c.id = t.category_id
    WHERE {where_clause}
    ORDER BY t.date DESC, t.id DESC
    """,
    (pattern,),
)

if not matches:
    st.warning("No transactions match this keyword.")
    st.stop()

if st.session_state.pop("bulk_clear_selection_before_widget", False):
    st.session_state["bulk_selected_transaction_ids"] = []

signature = (normalized_keyword, match_type)
if st.session_state.get("bulk_search_signature") != signature:
    st.session_state["bulk_search_signature"] = signature
    st.session_state["bulk_selected_transaction_ids"] = []

match_ids = [row["id"] for row in matches]
labels = {
    row["id"]: (
        f'{row["date"]} · {row["description"]} · {row["category_name"]}'
    )
    for row in matches
}

st.markdown(f"#### {len(matches):,} matching transactions")
st.dataframe(
    pd.DataFrame([
        {
            "Date": row["date"],
            "Description": row["description"],
            "Withdrawal": row["withdrawal"],
            "Deposit": row["deposit"],
            "Current category": row["category_name"],
        }
        for row in matches
    ]),
    width="stretch",
    hide_index=True,
)

select_all_col, clear_col, _ = st.columns([1.2, 1.2, 5])
with select_all_col:
    if st.button("Select all matches", width="stretch"):
        st.session_state["bulk_selected_transaction_ids"] = match_ids
with clear_col:
    if st.button("Clear selection", width="stretch"):
        st.session_state["bulk_selected_transaction_ids"] = []

selected_ids = st.multiselect(
    "Transactions to update",
    options=match_ids,
    format_func=lambda txn_id: labels[txn_id],
    key="bulk_selected_transaction_ids",
    help="Choose only the matching transactions that should receive the new category.",
)
st.caption(f"{len(selected_ids):,} of {len(matches):,} transactions selected.")

create_rule = st.checkbox(
    "Also save a reusable rule for future keyword matches",
    value=False,
    help="A saved rule can categorize future matches automatically. It does not change unselected transactions now.",
)

if st.button(
    f"Apply to {len(selected_ids):,} selected transaction(s)",
    type="primary",
    width="stretch",
    disabled=not selected_ids,
):
    selected_category_id = category_options[category_name]
    db.bulk_update_category(selected_ids, selected_category_id)

    if create_rule:
        db.create_rule(
            name=f"Bulk: {keyword.strip()[:30]}",
            match_type=match_type,
            pattern=keyword.strip(),
            category_id=selected_category_id,
            priority=100,
        )

    st.success(f"Updated {len(selected_ids):,} selected transactions to **{category_name}**.")
    st.session_state["bulk_clear_selection_before_widget"] = True
    st.rerun()
