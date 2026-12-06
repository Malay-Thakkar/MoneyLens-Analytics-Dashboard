"""
pages/4_Categories.py — Manage categories, rules, and fuzzy mapping settings.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import streamlit as st
import pandas as pd

from core.categorizer import Categorizer
from core.database import get_db
from utils.ui_helpers import apply_global_styles, page_header, section_divider, empty_state

st.set_page_config(page_title="Categories — SIP", page_icon="🏷️", layout="wide")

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
page_header("Categories", "Manage transaction categories, rules, and smart mappings", "🏷️")

tabs = st.tabs(["📂 Categories", "⚙️ Rule Engine", "🧠 Fuzzy Mappings"])

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Categories
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[0]:
    cats = db.get_categories()

    # ── Create new category ──
    with st.expander("➕ Create New Category", expanded=False):
        col_name, col_color, col_icon = st.columns([3, 1, 1])
        with col_name:
            new_cat_name = st.text_input("Category Name", placeholder="e.g. Groceries")
        with col_color:
            new_cat_color = st.color_picker("Color", value="#6366F1")
        with col_icon:
            new_cat_icon = st.text_input("Icon (emoji)", value="📌", max_chars=2)

        if st.button("✅ Create Category", key="create_cat"):
            if new_cat_name.strip():
                existing = db.get_category_by_name(new_cat_name.strip())
                if existing:
                    st.error("Category already exists.")
                else:
                    db.create_category(new_cat_name.strip(), new_cat_color, new_cat_icon)
                    st.success(f"Created: **{new_cat_name}**")
                    st.rerun()
            else:
                st.error("Name is required.")

    section_divider()

    # ── Merge categories ──
    with st.expander("🔀 Merge Categories", expanded=False):
        cat_names = [c["name"] for c in cats if not c["is_system"]]
        col_src, col_tgt = st.columns(2)
        with col_src:
            merge_from = st.selectbox("Merge FROM", options=cat_names, key="merge_from")
        with col_tgt:
            merge_to = st.selectbox("Merge INTO", options=cat_names, key="merge_to")
        if st.button("🔀 Merge", key="do_merge"):
            if merge_from == merge_to:
                st.error("Source and target must be different.")
            else:
                src = db.get_category_by_name(merge_from)
                tgt = db.get_category_by_name(merge_to)
                if src and tgt:
                    db.merge_categories(src["id"], tgt["id"])
                    st.success(f"Merged **{merge_from}** → **{merge_to}**")
                    st.rerun()

    section_divider()

    # ── Category list ──
    st.markdown("### 📋 All Categories")
    for cat in cats:
        col_a, col_b, col_c, col_d, col_e = st.columns([0.5, 3, 1.5, 1, 1])

        with col_a:
            st.markdown(
                f'<div style="width:24px;height:24px;background:{cat["color"]};'
                f'border-radius:6px;margin-top:8px;"></div>',
                unsafe_allow_html=True,
            )
        with col_b:
            st.markdown(f"**{cat['icon']} {cat['name']}**"
                        + ("  `system`" if cat["is_system"] else ""))
        with col_c:
            # Count transactions
            count_row = db._fetchone(
                "SELECT COUNT(*) AS n FROM transactions WHERE category_id=?", (cat["id"],)
            )
            st.caption(f"{count_row['n']:,} transactions" if count_row else "")
        with col_d:
            if not cat["is_system"]:
                new_name = st.text_input(
                    "Rename", value=cat["name"], key=f"rename_{cat['id']}",
                    label_visibility="collapsed",
                )
                if new_name != cat["name"] and st.button("✏️", key=f"save_rename_{cat['id']}"):
                    db.update_category(cat["id"], name=new_name)
                    st.rerun()
        with col_e:
            if not cat["is_system"]:
                others = db.get_category_by_name("Others")
                fallback_id = others["id"] if others else 1
                if st.button("🗑️", key=f"del_cat_{cat['id']}",
                             help=f"Delete & move transactions to Others"):
                    db.delete_category(cat["id"], fallback_id)
                    st.success(f"Deleted: {cat['name']}")
                    st.rerun()

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Rule Engine
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[1]:
    cats = db.get_categories()
    cat_map = {c["name"]: c["id"] for c in cats}

    # ── Create rule ──
    with st.expander("➕ Create New Rule", expanded=False):
        col1, col2, col3, col4 = st.columns([2, 1.5, 2, 1])
        with col1:
            rule_name    = st.text_input("Rule Name", placeholder="e.g. Amazon Shopping")
        with col2:
            match_type   = st.selectbox("Match Type", ["contains", "startswith", "regex", "fuzzy"])
        with col3:
            pattern      = st.text_input("Pattern", placeholder="e.g. AMAZON")
        with col4:
            rule_cat     = st.selectbox("Category", options=list(cat_map.keys()), key="rule_cat")
        priority = st.slider("Priority (lower = higher priority)", 1, 999, 100)

        if st.button("✅ Create Rule", key="create_rule"):
            if rule_name.strip() and pattern.strip():
                db.create_rule(
                    name=rule_name.strip(),
                    match_type=match_type,
                    pattern=pattern.strip(),
                    category_id=cat_map[rule_cat],
                    priority=priority,
                )
                st.success(f"Rule created: **{rule_name}**")
                # ⚠️ Create Categorizer AFTER the rule is written so its cache is fresh
                with st.spinner("Applying new rule to all existing transactions…"):
                    c = Categorizer(db)   # fresh instance reads the new rule
                    c.reload()            # explicit reload for safety
                    all_txns = db.get_transactions(limit=200_000)
                    updated = 0
                    for txn in all_txns:
                        cat_id = c.categorize(txn["description"])
                        if cat_id and cat_id != txn.get("category_id"):
                            db.update_transaction_category(txn["id"], cat_id)
                            updated += 1
                    st.info(f"Re-categorized {updated} transactions.")
                st.rerun()
            else:
                st.error("Name and pattern are required.")


    section_divider()

    # ── Rules table ──
    rules = db.get_rules(active_only=False)
    if not rules:
        empty_state("No rules configured yet.", "⚙️")
    else:
        st.markdown("### ⚙️ Active Rules")
        rules_df = pd.DataFrame(rules)[
            ["id", "name", "match_type", "pattern", "category_name", "priority", "is_active", "hit_count"]
        ].rename(columns={
            "match_type":     "Type",
            "pattern":        "Pattern",
            "category_name":  "Category",
            "priority":       "Priority",
            "is_active":      "Active",
            "hit_count":      "Hits",
        })

        for rule in rules:
            col_r1, col_r2, col_r3, col_r4, col_r5, col_r6 = st.columns([2, 1.5, 2, 1.5, 0.8, 0.8])
            with col_r1:
                st.markdown(f"**{rule['name']}**")
                st.caption(f"Pattern: `{rule['pattern']}`")
            with col_r2:
                st.caption(f"Type: `{rule['match_type']}`")
            with col_r3:
                st.caption(f"→ {rule.get('category_name', '?')}")
            with col_r4:
                st.caption(f"Priority: {rule['priority']} | Hits: {rule['hit_count']:,}")
            with col_r5:
                is_active = bool(rule["is_active"])
                if st.toggle("On", value=is_active, key=f"rule_toggle_{rule['id']}") != is_active:
                    db.update_rule(rule["id"], is_active=not is_active)
                    st.rerun()
            with col_r6:
                if st.button("🗑️", key=f"del_rule_{rule['id']}"):
                    db.delete_rule(rule["id"])
                    st.rerun()

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Fuzzy Mappings
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[2]:
    st.markdown("### 🧠 Smart Merchant Mappings")
    st.caption(
        "These are learned mappings between merchant names and categories. "
        "They power the fuzzy auto-categorizer."
    )

    # Threshold slider
    current_threshold = int(db.get_setting("fuzzy_threshold", "80"))
    new_threshold = st.slider(
        "Fuzzy Match Threshold", 50, 100, current_threshold,
        help="Lower = more lenient (more matches). Higher = stricter.",
    )
    if new_threshold != current_threshold:
        db.set_setting("fuzzy_threshold", str(new_threshold))
        st.success(f"Threshold updated to {new_threshold}")

    section_divider()

    # Test fuzzy
    with st.expander("🔬 Test Fuzzy Matching"):
        test_desc = st.text_input("Test Description", placeholder="e.g. Amazon Pay India")
        if test_desc:
            c = Categorizer(db)
            suggestion = c.get_suggestion(test_desc, threshold=new_threshold)
            if suggestion:
                cat = suggestion["category"]
                source = suggestion["source"]
                conf = suggestion["confidence"]
                st.success(
                    f"→ **{cat['icon']} {cat['name']}** "
                    f"(source: `{source}`, confidence: {conf:.0%})"
                )
            else:
                st.warning("No match found. Would be assigned to **Others**.")

    section_divider()

    # Mappings table
    mappings = db.get_mappings()
    cats = db.get_categories()
    cat_id_map = {c["id"]: c["name"] for c in cats}
    cat_name_map = {c["name"]: c["id"] for c in cats}

    if not mappings:
        empty_state(
            "No merchant mappings yet. Categorize a transaction to learn the first mapping.",
            "🧠",
        )
    else:
        st.markdown(f"**{len(mappings):,}** learned mappings")
        for m in mappings[:200]:  # Show first 200
            col_m1, col_m2, col_m3 = st.columns([4, 3, 1])
            with col_m1:
                st.code(m["merchant_key"])
            with col_m2:
                current_cat_name = cat_id_map.get(m["category_id"], "?")
                new_cat_name = st.selectbox(
                    "Category",
                    options=list(cat_name_map.keys()),
                    index=list(cat_name_map.keys()).index(current_cat_name)
                    if current_cat_name in cat_name_map else 0,
                    key=f"mapping_cat_{m['id']}",
                    label_visibility="collapsed",
                )
                if new_cat_name != current_cat_name:
                    db.upsert_mapping(
                        m["merchant_key"], cat_name_map[new_cat_name], source="manual"
                    )
                    st.rerun()
            with col_m3:
                st.caption(f"{m['confidence']:.0%} | {m['source']}")
