"""
pages/3_Transactions.py — Transaction table with full inline editing.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta
from typing import List, Optional

import pandas as pd
import streamlit as st

from core.categorizer import Categorizer
from core.config import BANK_CODES, TRANSACTION_TYPES, settings
from core.database import get_db
from core.export import export_csv, export_excel
from utils.ui_helpers import (
    apply_global_styles,
    empty_state,
    format_inr,
    page_header,
    section_divider,
)

st.set_page_config(page_title="Transactions — SIP", page_icon="📋", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }
.stButton > button {
    background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
    color: white !important; border: none !important;
    border-radius: 10px !important; font-weight: 600 !important;
}
.edit-panel {
    background: #1E293B; border-radius: 12px; padding: 1rem 1.2rem;
    border: 1px solid #334155; margin-bottom: 0.75rem;
}
.txn-desc { font-weight: 600; color: #E2E8F0; font-size: 0.9rem; }
.txn-meta { color: #64748B; font-size: 0.8rem; }
div[data-testid="stExpander"] details { border: 1px solid #1E293B !important; }
</style>
""", unsafe_allow_html=True)
apply_global_styles()

db = get_db()
page_header("Transactions", "Browse, search, filter, edit and manage all transactions", "📋")

# ─── Sidebar filters ──────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 🔍 Search & Filter")

    search_term = st.text_input("🔎 Search", placeholder="Description, reference, category…")

    banks_all = [b["code"] for b in db._fetchall("SELECT code FROM banks")]
    selected_banks = st.multiselect(
        "Bank",
        options=banks_all,
        format_func=lambda x: BANK_CODES.get(x, x),
    )

    cats = db.get_categories()
    cat_map = {c["name"]: c["id"] for c in cats}
    cat_id_map = {c["id"]: c for c in cats}
    selected_cat_names = st.multiselect("Category", options=list(cat_map.keys()))
    selected_cat_ids = [cat_map[n] for n in selected_cat_names] if selected_cat_names else None

    col1, col2 = st.columns(2)
    with col1:
        date_from = st.date_input("From", value=date.today() - timedelta(days=365))
    with col2:
        date_to = st.date_input("To", value=date.today())

    txn_type = st.selectbox("Type", options=["All"] + TRANSACTION_TYPES)
    txn_type_val = txn_type if txn_type != "All" else None

    min_amt = st.number_input("Min Amount", value=0.0, min_value=0.0)
    max_amt = st.number_input("Max Amount", value=0.0, min_value=0.0)

    rows_per_page = st.slider("Rows per page", 10, 200, settings.rows_per_page, 10)
    page_num = st.number_input("Page", min_value=1, value=1, step=1)

    st.markdown("---")
    st.markdown("### ⚙️ Options")
    update_similar_desc = st.checkbox(
        "Auto-update matching descriptions",
        value=True,
        help="When you change a transaction's category, apply it to all other transactions with the same description."
    )

    st.markdown("---")
    st.markdown("### ⚡ Quick Actions")

    if st.button("🔄 Re-apply All Rules", width="stretch", key="reapply_rules_btn"):
        with st.spinner("Applying all rules to every transaction…"):
            # Fresh Categorizer so it picks up newly created rules
            c = Categorizer(db)
            all_txns = db.get_transactions(limit=200_000)
            updated = 0
            for txn in all_txns:
                cat_id = c.categorize(txn["description"])
                if cat_id and cat_id != txn.get("category_id"):
                    db.update_transaction_category(txn["id"], cat_id)
                    updated += 1
        st.success(f"✅ Updated {updated} transactions")
        st.rerun()

# ─── Load data ────────────────────────────────────────────────────────────────
offset = (page_num - 1) * rows_per_page
total_count = db.count_transactions(
    bank_codes=selected_banks or None,
    category_ids=selected_cat_ids,
    date_from=str(date_from),
    date_to=str(date_to),
    search_term=search_term,
)

transactions = db.get_transactions(
    bank_codes=selected_banks or None,
    category_ids=selected_cat_ids,
    date_from=str(date_from),
    date_to=str(date_to),
    search_term=search_term,
    txn_type=txn_type_val,
    min_amount=min_amt if min_amt > 0 else None,
    max_amount=max_amt if max_amt > 0 else None,
    limit=rows_per_page,
    offset=offset,
)

# ─── Summary row ──────────────────────────────────────────────────────────────
sym = st.session_state.get("currency_symbol", "₹")
col_a, col_b, col_c, col_d = st.columns(4)
col_a.metric("🔢 Total Rows", f"{total_count:,}")

if transactions:
    df_page = pd.DataFrame(transactions)
    col_b.metric("💸 Page Withdrawals", f"{sym}{df_page['withdrawal'].sum():,.0f}")
    col_c.metric("💰 Page Deposits",    f"{sym}{df_page['deposit'].sum():,.0f}")
    col_d.metric("📄 Page",             f"{page_num} / {max(1, -(-total_count // rows_per_page))}")

section_divider()

if not transactions:
    empty_state("No transactions match your filters.", "🔍")
    st.stop()

df = pd.DataFrame(transactions)

# ─── Export buttons ───────────────────────────────────────────────────────────
exp_col1, exp_col2, exp_col3 = st.columns([1, 1, 6])
with exp_col1:
    all_txns = db.get_transactions(
        bank_codes=selected_banks or None,
        category_ids=selected_cat_ids,
        date_from=str(date_from),
        date_to=str(date_to),
        search_term=search_term,
        limit=100_000,
    )
    csv_bytes = export_csv(all_txns)
    st.download_button(
        "📥 CSV",
        data=csv_bytes,
        file_name="transactions.csv",
        mime="text/csv",
        width="stretch",
    )
with exp_col2:
    xlsx_bytes = export_excel(all_txns)
    st.download_button(
        "📊 Excel",
        data=xlsx_bytes,
        file_name="transactions.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )

section_divider()

# ─── View Mode Toggle ─────────────────────────────────────────────────────────
view_mode = st.radio(
    "View mode",
    ["📋 Table View", "✏️ Edit View"],
    horizontal=True,
    label_visibility="collapsed",
)

# =============================================================================
# TABLE VIEW — AgGrid
# =============================================================================
if view_mode == "📋 Table View":
    try:
        from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode, DataReturnMode, JsCode

        display_cols = [
            "id", "date", "description", "withdrawal", "deposit", "balance",
            "category_name", "transaction_type", "notes", "bank_name", "cheque_number", "reference",
        ]
        display_cols = [c for c in display_cols if c in df.columns]
        df_display = df[display_cols].copy()
        if "notes" in df_display.columns:
            df_display["notes"] = df_display["notes"].fillna("")
        df_display["date"] = pd.to_datetime(df_display["date"], errors="coerce").dt.strftime("%d %b %Y")

        gb = GridOptionsBuilder.from_dataframe(df_display)
        gb.configure_default_column(
            resizable=True, sortable=True, filter=True, min_width=80,
        )
        if "id" in df_display.columns:
            gb.configure_column("id", hide=True)
            
        gb.configure_column("description",    minWidth=250, wrapText=True, autoHeight=True)
        gb.configure_column("withdrawal",     type=["numericColumn", "numberColumnFilter"],
                            valueFormatter="'₹' + x.toLocaleString('en-IN', {minimumFractionDigits:2})")
        gb.configure_column("deposit",        type=["numericColumn", "numberColumnFilter"],
                            valueFormatter="'₹' + x.toLocaleString('en-IN', {minimumFractionDigits:2})")
        gb.configure_column("balance",        type=["numericColumn", "numberColumnFilter"],
                            valueFormatter="'₹' + x.toLocaleString('en-IN', {minimumFractionDigits:2})")
        
        gb.configure_column("category_name",  header_name="Category", editable=True,
                            cellEditor="agSelectCellEditor",
                            cellEditorParams={"values": sorted(cat_map.keys())})
        gb.configure_column("transaction_type", header_name="Type", editable=True,
                            cellEditor="agSelectCellEditor",
                            cellEditorParams={"values": sorted(TRANSACTION_TYPES)})
        gb.configure_column("notes", header_name="Remark", editable=True)
        
        gb.configure_selection("multiple", use_checkbox=True)
        gb.configure_pagination(paginationAutoPageSize=False, paginationPageSize=rows_per_page)
        gb.configure_grid_options(domLayout="normal", rowHeight=38)

        grid_opts = gb.build()

        cell_style_jscode = JsCode("""
            function(params) {
                if (params.colDef.field === 'withdrawal' && params.value > 0) {
                    return { 'color': '#EF4444', 'fontWeight': '600' };
                }
                if (params.colDef.field === 'deposit' && params.value > 0) {
                    return { 'color': '#10B981', 'fontWeight': '600' };
                }
                return {};
            }
        """)
        grid_opts["columnDefs"] = [
            {**col, "cellStyle": cell_style_jscode}
            if col.get("field") in ["withdrawal", "deposit"] else col
            for col in grid_opts.get("columnDefs", [])
        ]

        grid_response = AgGrid(
            df_display,
            gridOptions=grid_opts,
            update_mode=GridUpdateMode.MODEL_CHANGED,
            data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
            fit_columns_on_grid_load=False,
            theme="streamlit",
            height=520,
            allow_unsafe_jscode=True,
            key="txn_grid",
        )

        # ── Handle inline edit from AgGrid ──
        if grid_response.get("data") is not None:
            updated_df = pd.DataFrame(grid_response["data"])
            categorizer = Categorizer(db)
            
            orig_data = {
                int(r["id"]): {
                    "category_name": r.get("category_name"),
                    "transaction_type": r.get("transaction_type"),
                    "notes": r.get("notes") or ""
                }
                for r in transactions if "id" in r
            }
            
            any_changes = False
            for _, row in updated_df.iterrows():
                txn_id = int(row["id"]) if "id" in row else None
                if txn_id and txn_id in orig_data:
                    old_vals = orig_data[txn_id]
                    
                    # 1. Category Change
                    new_cat_name = row.get("category_name")
                    if new_cat_name != old_vals["category_name"]:
                        new_cat = db.get_category_by_name(new_cat_name)
                        if new_cat:
                            desc = next((t.get("description", "") for t in transactions if t.get("id") == txn_id), "")
                            if desc:
                                if update_similar_desc:
                                    similar_txns = db._fetchall("SELECT id FROM transactions WHERE description = ?", (desc,))
                                    similar_ids = [int(r["id"]) for r in similar_txns]
                                    if similar_ids:
                                        db.bulk_update_category(similar_ids, new_cat["id"])
                                else:
                                    db.update_transaction_category(txn_id, new_cat["id"])
                                
                                categorizer.learn_mapping(desc, new_cat["id"], source="manual")
                            any_changes = True
                            
                    # 2. Type Change
                    new_type = row.get("transaction_type")
                    if new_type != old_vals["transaction_type"]:
                        db._execute(
                            "UPDATE transactions SET transaction_type=?, updated_at=? WHERE id=?",
                            (new_type, db._now(), txn_id),
                        )
                        any_changes = True
                        
                    # 3. Remark Change
                    new_notes = row.get("notes") or ""
                    if new_notes != old_vals["notes"]:
                        db.update_transaction_notes(txn_id, new_notes)
                        any_changes = True
            
            if any_changes:
                st.rerun()

        # ── Bulk category update via selected rows ──
        selected_rows = grid_response.get("selected_rows", [])
        if selected_rows and len(selected_rows) > 0:
            st.markdown(f"**{len(selected_rows)} rows selected**")
            bulk_cat = st.selectbox(
                "Assign category to selected",
                options=list(cat_map.keys()),
                key="bulk_cat_select",
            )
            if st.button("✅ Apply to Selected", key="bulk_apply"):
                cat_id = cat_map[bulk_cat]
                sel_df = pd.DataFrame(selected_rows)
                txn_ids = []
                for _, sel_row in sel_df.iterrows():
                    if "id" in sel_row and pd.notna(sel_row["id"]):
                        txn_ids.append(int(sel_row["id"]))
                if txn_ids:
                    db.bulk_update_category(txn_ids, cat_id)
                    st.success(f"Updated {len(txn_ids)} transactions → {bulk_cat}")
                    st.rerun()

    except Exception as e:
        st.warning(f"AgGrid not available ({e}). Showing standard table.")
        display_cols = [
            "date", "description", "withdrawal", "deposit", "balance",
            "category_name", "transaction_type", "bank_name",
        ]
        display_cols = [c for c in display_cols if c in df.columns]
        df_display = df[display_cols].copy()
        df_display["date"] = pd.to_datetime(df_display["date"], errors="coerce").dt.strftime("%d %b %Y")
        st.dataframe(df_display, width="stretch", height=520)

# =============================================================================
# EDIT VIEW — Individual transaction editor cards
# =============================================================================
else:
    st.markdown("### ✏️ Edit Transactions")
    st.caption("Click any transaction to expand and edit its category, type, and remark.")

    # Bulk-select helpers
    all_ids = list(df["id"].astype(int)) if "id" in df.columns else []
    bulk_col1, bulk_col2, bulk_col3 = st.columns([2, 2, 4])

    with bulk_col1:
        bulk_cat_edit = st.selectbox(
            "Bulk category",
            options=list(cat_map.keys()),
            key="bulk_cat_edit_view",
        )
    with bulk_col2:
        bulk_scope = st.selectbox(
            "Apply to",
            options=["All on this page", "Only uncategorized (Others)"],
            key="bulk_scope",
        )

    with bulk_col3:
        st.write("")  # spacer
        if st.button("⚡ Apply Bulk Category", key="bulk_apply_edit"):
            cat_id = cat_map[bulk_cat_edit]
            others_cat = db.get_category_by_name("Others")
            others_id = others_cat["id"] if others_cat else None

            target_ids = all_ids
            if bulk_scope == "Only uncategorized (Others)" and others_id:
                target_ids = [
                    int(row["id"]) for _, row in df.iterrows()
                    if row.get("category_id") == others_id
                ]

            if target_ids:
                db.bulk_update_category(target_ids, cat_id)
                st.success(f"✅ Updated {len(target_ids)} transactions → **{bulk_cat_edit}**")
                st.rerun()
            else:
                st.info("No matching transactions to update.")

    section_divider()

    # ── Per-transaction edit cards ──────────────────────────────────────────────
    for idx, row in df.iterrows():
        txn_id = int(row["id"]) if "id" in row else None
        withdrawal = float(row.get("withdrawal", 0) or 0)
        deposit    = float(row.get("deposit", 0) or 0)
        balance    = float(row.get("balance", 0) or 0)
        cat_name   = row.get("category_name", "Others") or "Others"
        txn_type_cur = row.get("transaction_type", "UNKNOWN") or "UNKNOWN"
        remark_cur = row.get("notes", "") or ""
        desc       = str(row.get("description", ""))
        txn_date   = str(row.get("date", ""))
        bank_name  = str(row.get("bank_name", ""))

        # Color badge for debit/credit
        if withdrawal > 0:
            amount_html = f'<span style="color:#EF4444;font-weight:700">- ₹{withdrawal:,.2f}</span>'
        else:
            amount_html = f'<span style="color:#10B981;font-weight:700">+ ₹{deposit:,.2f}</span>'

        cat_icon = cat_id_map.get(row.get("category_id"), {}).get("icon", "📌") if row.get("category_id") else "📌"
        label = f"{txn_date}  |  {desc[:55]}{'…' if len(desc) > 55 else ''}  |  {cat_icon} {cat_name}"

        with st.expander(label, expanded=False):
            st.markdown(f"""
            <div style="margin-bottom:0.5rem">
                <span class="txn-desc">{desc}</span><br/>
                <span class="txn-meta">{txn_date} &nbsp;·&nbsp; {bank_name} &nbsp;·&nbsp; Balance: ₹{balance:,.2f}</span>
                &nbsp;&nbsp;{amount_html}
            </div>
            """, unsafe_allow_html=True)

            e1, e2, e3 = st.columns([2, 2, 3])

            with e1:
                # Category dropdown
                cat_options = sorted(cat_map.keys())
                current_cat_idx = cat_options.index(cat_name) if cat_name in cat_options else 0
                new_cat = st.selectbox(
                    "📂 Category",
                    options=cat_options,
                    index=current_cat_idx,
                    key=f"cat_{txn_id}_{idx}",
                )

            with e2:
                # Transaction type dropdown
                type_options = TRANSACTION_TYPES
                current_type_idx = type_options.index(txn_type_cur) if txn_type_cur in type_options else 0
                new_type = st.selectbox(
                    "🏷️ Type",
                    options=type_options,
                    index=current_type_idx,
                    key=f"type_{txn_id}_{idx}",
                )

            with e3:
                new_remark = st.text_input(
                    "Remark (optional)",
                    value=remark_cur,
                    placeholder="Add a short remark",
                    key=f"remark_{txn_id}_{idx}",
                )

            save_col, learn_col, _ = st.columns([1, 1.5, 4])

            with save_col:
                if st.button("💾 Save", key=f"save_{txn_id}_{idx}", width="stretch"):
                    if txn_id:
                        # Category changed?
                        new_cat_obj = db.get_category_by_name(new_cat)
                        if new_cat_obj and new_cat != cat_name:
                            if update_similar_desc:
                                similar_txns = db._fetchall("SELECT id FROM transactions WHERE description = ?", (desc,))
                                similar_ids = [int(r["id"]) for r in similar_txns]
                                if similar_ids:
                                    db.bulk_update_category(similar_ids, new_cat_obj["id"])
                            else:
                                db.update_transaction_category(txn_id, new_cat_obj["id"])

                        # Type changed?
                        if new_type != txn_type_cur:
                            db._execute(
                                "UPDATE transactions SET transaction_type=?, updated_at=? WHERE id=?",
                                (new_type, db._now(), txn_id),
                            )

                        # Remark changed?
                        if new_remark != remark_cur:
                            db.update_transaction_notes(txn_id, new_remark)

                        st.success("Saved ✓")
                        st.rerun()

            with learn_col:
                if st.button("🧠 Save & Learn Rule", key=f"learn_{txn_id}_{idx}", width="stretch"):
                    if txn_id and new_cat != cat_name:
                        new_cat_obj = db.get_category_by_name(new_cat)
                        if new_cat_obj:
                            db.update_transaction_category(txn_id, new_cat_obj["id"])
                            # Auto-create a "contains" rule based on a key phrase
                            # Extract the meaningful part (first UPI counterpart or full desc)
                            desc_parts = [p.strip() for p in desc.split("/") if p.strip() and len(p.strip()) > 3]
                            rule_pattern = desc_parts[1] if len(desc_parts) > 1 else desc[:30]
                            # Don't create duplicate rule
                            existing_rules = db.get_rules(active_only=False)
                            pattern_exists = any(
                                r["pattern"].upper() == rule_pattern.upper()
                                for r in existing_rules
                            )
                            if not pattern_exists:
                                db.create_rule(
                                    name=f"Auto: {new_cat} — {rule_pattern[:30]}",
                                    match_type="contains",
                                    pattern=rule_pattern,
                                    category_id=new_cat_obj["id"],
                                    priority=50,
                                )
                                st.success(f"✅ Saved + created rule: `{rule_pattern}` → **{new_cat}**")
                            else:
                                # Learn fuzzy mapping only
                                c = Categorizer(db)
                                c.learn_mapping(desc, new_cat_obj["id"], source="manual")
                                st.success(f"✅ Saved + learned mapping for **{new_cat}**")
                            st.rerun()
                    elif new_cat == cat_name:
                        st.info("Change the category first.")
