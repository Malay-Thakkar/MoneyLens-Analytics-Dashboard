"""
pages/7_Settings.py — Application settings: theme, currency, date format, import/export config.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import json
import streamlit as st

from core.database import get_db
from core.config import settings
from utils.ui_helpers import apply_global_styles, page_header, section_divider

st.set_page_config(page_title="Settings — SIP", page_icon="⚙️", layout="wide")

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
page_header("Settings", "Configure preferences, currency, formats, and data management", "⚙️")

tabs = st.tabs(["🎨 Display", "🗄️ Data Management", "📤 Export Config", "ℹ️ About"])

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Display Settings
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[0]:
    st.markdown("### 🎨 Display Preferences")

    current = db.get_all_settings()

    col1, col2 = st.columns(2)

    with col1:
        currency_symbol = st.text_input(
            "Currency Symbol",
            value=current.get("currency_symbol", "₹"),
            max_chars=3,
            help="Symbol shown next to amounts (₹, $, €, £ etc.)"
        )

        date_format = st.selectbox(
            "Date Format",
            options=["%d %b %Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"],
            index=["%d %b %Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"].index(
                current.get("date_format", "%d %b %Y")
            ),
            help="How dates are displayed throughout the app",
        )
        st.caption(f"Preview: {__import__('datetime').date.today().strftime(date_format)}")

    with col2:
        rows_per_page = st.number_input(
            "Default Rows Per Page",
            value=int(current.get("rows_per_page", "50")),
            min_value=10, max_value=500, step=10,
        )

        fuzzy_threshold = st.slider(
            "Auto-Categorization Threshold",
            min_value=50, max_value=100,
            value=int(current.get("fuzzy_threshold", "80")),
            help="Higher = stricter fuzzy matching. Lower = more automatic matches.",
        )
        st.caption(f"Current: {fuzzy_threshold}% similarity required for auto-match")

    section_divider()

    if st.button("💾 Save Display Settings", width="stretch"):
        db.set_setting("currency_symbol",  currency_symbol)
        db.set_setting("date_format",      date_format)
        db.set_setting("rows_per_page",    str(rows_per_page))
        db.set_setting("fuzzy_threshold",  str(fuzzy_threshold))

        # Update session state immediately
        st.session_state["currency_symbol"] = currency_symbol
        st.session_state["date_format"]     = date_format
        st.session_state["fuzzy_threshold"] = fuzzy_threshold

        st.success("✅ Settings saved successfully!")

    section_divider("Category Colours")
    cats = db.get_categories()
    st.markdown("Adjust the colour of each category:")
    cols = st.columns(4)
    for i, cat in enumerate(cats):
        with cols[i % 4]:
            new_color = st.color_picker(
                f"{cat['icon']} {cat['name']}",
                value=cat["color"],
                key=f"cat_color_{cat['id']}",
            )
            if new_color != cat["color"]:
                db.update_category(cat["id"], color=new_color)
                st.rerun()

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Data Management
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[1]:
    st.markdown("### 🗄️ Data Management")

    # Database stats
    summary = db.get_transaction_summary()
    docs    = db.get_documents()
    cats    = db.get_categories()
    rules   = db.get_rules(active_only=False)
    mappings= db.get_mappings()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📄 Documents",    len(docs))
    col2.metric("🔢 Transactions", f"{summary.get('total_count', 0):,}")
    col3.metric("🏷️ Categories",   len(cats))
    col4.metric("⚙️ Rules",        len(rules))

    col5, col6 = st.columns(2)
    col5.metric("🧠 Learned Mappings", len(mappings))
    col6.metric("📅 Date Range",
                f"{summary.get('date_from', 'N/A')} → {summary.get('date_to', 'N/A')}")

    section_divider()

    # Clear cache
    st.markdown("#### 🗑️ Maintenance Actions")

    col_a, col_b, col_c = st.columns(3)

    with col_a:
        if st.button("🧹 Clear Analytics Cache", width="stretch"):
            db.clear_cache()
            st.cache_data.clear()
            st.success("Cache cleared!")

    with col_b:
        if st.button("🗑️ Clear All Mappings", width="stretch"):
            with db.get_connection() as conn:
                conn.execute("DELETE FROM mappings")
            st.success("All learned mappings cleared.")
            st.rerun()

    with col_c:
        st.warning("⚠️ Danger Zone", icon="⚠️")
        delete_confirm = st.checkbox("I understand this will delete ALL data", key="delete_all_confirm")
        if delete_confirm:
            if st.button("💥 Delete All Transactions", width="stretch", type="primary"):
                with db.get_connection() as conn:
                    conn.execute("DELETE FROM transactions")
                    conn.execute("DELETE FROM documents")
                    conn.execute("DELETE FROM mappings")
                    conn.execute("DELETE FROM analytics_cache")
                st.cache_data.clear()
                st.success("All transaction data deleted.")
                st.rerun()

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Import/Export Settings Config
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[2]:
    st.markdown("### 📤 Export Application Configuration")
    st.caption("Export rules and category mappings as JSON for backup or migration.")

    col_exp, col_imp = st.columns(2)

    with col_exp:
        st.markdown("#### ⬇️ Export Config")

        config_data = {
            "settings":   db.get_all_settings(),
            "categories": [
                {"name": c["name"], "color": c["color"], "icon": c["icon"]}
                for c in db.get_categories()
            ],
            "rules": [
                {
                    "name":       r["name"],
                    "match_type": r["match_type"],
                    "pattern":    r["pattern"],
                    "category":   r.get("category_name", ""),
                    "priority":   r["priority"],
                    "is_active":  r["is_active"],
                }
                for r in db.get_rules(active_only=False)
            ],
            "mappings": [
                {
                    "merchant_key": m["merchant_key"],
                    "category_id":  m["category_id"],
                    "confidence":   m["confidence"],
                }
                for m in db.get_mappings()
            ],
        }

        config_json = json.dumps(config_data, indent=2, ensure_ascii=False)
        st.download_button(
            "⬇️ Export Config (JSON)",
            data=config_json.encode("utf-8"),
            file_name="sip_config.json",
            mime="application/json",
            width="stretch",
        )

        st.caption(f"Config contains: {len(config_data['rules'])} rules, "
                   f"{len(config_data['mappings'])} mappings, "
                   f"{len(config_data['categories'])} categories")

    with col_imp:
        st.markdown("#### ⬆️ Import Config")
        uploaded_cfg = st.file_uploader(
            "Upload sip_config.json",
            type=["json"],
            key="config_upload",
        )
        if uploaded_cfg:
            try:
                imported = json.loads(uploaded_cfg.read())
                preview_rules    = imported.get("rules", [])
                preview_cats     = imported.get("categories", [])
                preview_mappings = imported.get("mappings", [])

                st.success(
                    f"Loaded: {len(preview_cats)} categories, "
                    f"{len(preview_rules)} rules, {len(preview_mappings)} mappings"
                )

                if st.button("✅ Apply Config", width="stretch"):
                    # Import settings
                    for k, v in imported.get("settings", {}).items():
                        db.set_setting(k, str(v))

                    # Import categories (skip if already exists)
                    for cat in preview_cats:
                        existing = db.get_category_by_name(cat["name"])
                        if not existing:
                            db.create_category(cat["name"], cat.get("color", "#6366F1"), cat.get("icon", "📌"))
                        else:
                            db.update_category(existing["id"], color=cat.get("color", existing["color"]))

                    # Import rules
                    cats_refreshed = {c["name"]: c["id"] for c in db.get_categories()}
                    for rule in preview_rules:
                        cat_id = cats_refreshed.get(rule.get("category"))
                        if cat_id:
                            db.create_rule(
                                name=rule["name"],
                                match_type=rule["match_type"],
                                pattern=rule["pattern"],
                                category_id=cat_id,
                                priority=rule.get("priority", 100),
                            )

                    st.success("Configuration imported successfully!")
                    st.rerun()
            except Exception as e:
                st.error(f"Invalid config file: {e}")

# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — About
# ═══════════════════════════════════════════════════════════════════════════════
with tabs[3]:
    st.markdown("""
    <div style="text-align:center;padding:2rem 0;">
        <div style="font-size:4rem;margin-bottom:1rem;">💎</div>
        <h2 style="
            background:linear-gradient(135deg,#6366F1,#EC4899);
            -webkit-background-clip:text;-webkit-text-fill-color:transparent;
            font-size:2rem;font-weight:800;
        ">Statement Intelligence Platform</h2>
        <p style="color:#64748B;">v1.0.0 — Production Ready</p>
    </div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("""
        #### ✅ Features
        - Multi-bank PDF parsing (ICICI, SBI, BOB, Axis, HDFC, IDFC, Kotak)
        - Auto bank detection from PDF header
        - Smart fuzzy auto-categorization (RapidFuzz)
        - Rule engine with keyword/regex/fuzzy matching
        - Interactive Plotly dashboards (12+ chart types)
        - Enterprise AgGrid transaction table
        - Excel, CSV, PDF export with charts
        - Recurring payment & subscription detection
        - Salary detection
        - Anomaly & duplicate detection
        - Full-text search across all fields
        """)

    with col2:
        st.markdown("""
        #### 🔮 Phase 2 (Roadmap)
        - Natural language Q&A: *"How much on food in March?"*
        - LLM-powered insights and recommendations
        - RAG over transaction history
        - Credit card statement support
        - Invoice upload and parsing
        - Multi-user support with auth

        #### 🛠️ Tech Stack
        - **Frontend:** Streamlit + Plotly + AgGrid
        - **Database:** SQLite (WAL mode)
        - **Parsing:** pdfplumber + camelot + tabula
        - **Fuzzy:** RapidFuzz
        - **Export:** openpyxl + reportlab
        - **Package Manager:** uv
        """)

    section_divider()
    st.markdown("""
    <div style="text-align:center;color:#475569;font-size:0.8rem;">
    Built with ❤️ using Python + Streamlit &nbsp;|&nbsp; Clean Architecture &nbsp;|&nbsp; Production Ready
    </div>
    """, unsafe_allow_html=True)
