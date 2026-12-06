"""
pages/1_Upload.py — PDF & CSV upload, bank selection, parsing pipeline UI.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import hashlib
import time
from pathlib import Path
from typing import List

import streamlit as st

from core.config import BANK_DISPLAY_OPTIONS, BANK_NAME_TO_CODE, settings
from core.database import get_db
from core.transaction_parser import TransactionParser
from utils.ui_helpers import apply_global_styles, page_header, status_badge, empty_state

st.set_page_config(page_title="Upload — SIP", page_icon="📤", layout="wide")

# Global CSS (minimal; main app.py has full CSS)
st.markdown("""
<style>
html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
#MainMenu, footer, header { visibility: hidden; }
.stButton > button {
    background: linear-gradient(135deg, #6366F1, #8B5CF6) !important;
    color: white !important; border: none !important;
    border-radius: 10px !important; font-weight: 600 !important;
}
.format-card {
    background: linear-gradient(135deg, #1A1A2E, #0F0F1A);
    border: 1px solid #1E293B;
    border-radius: 12px;
    padding: 0.85rem 1rem;
    margin-bottom: 0.5rem;
    font-size: 0.78rem;
    color: #94A3B8;
}
.format-card b { color: #E2E8F0; }
.format-card .badge {
    display: inline-block;
    background: linear-gradient(135deg, #6366F1, #8B5CF6);
    color: white;
    border-radius: 6px;
    padding: 1px 8px;
    font-size: 0.7rem;
    font-weight: 600;
    margin-bottom: 4px;
}
</style>
""", unsafe_allow_html=True)
apply_global_styles()

db = get_db()
page_header("Upload Statements", "Import PDF or CSV bank statements for analysis", "📤")

# ─── Format info expander ─────────────────────────────────────────────────────
with st.expander("📋 Supported CSV Formats (click to expand)", expanded=False):
    st.markdown("""
<div class="format-card">
  <span class="badge">BOB — Bank of Baroda</span><br>
  <b>Headers:</b> TRAN DATE · VALUE DATE · NARRATION · CHQ.NO. · WITHDRAWAL(DR) · DEPOSIT(CR) · BALANCE(INR)
</div>
<div class="format-card">
  <span class="badge">ICICI — Simple Format</span><br>
  <b>Headers:</b> DATE · MODE · PARTICULARS · DEPOSITS · WITHDRAWALS · BALANCE
</div>
<div class="format-card">
  <span class="badge">ICICI — Detailed Format</span><br>
  <b>Headers:</b> S No. · Value Date · Transaction Date · Cheque Number · Transaction Remarks · Withdrawal Amount(INR) · Deposit Amount(INR) · Balance(INR)
</div>
<p style="color:#64748B;font-size:0.75rem;margin-top:8px;">
  ℹ️ Format is <b>auto-detected</b> from the CSV header row — extra blank columns and metadata rows are safely skipped.
</p>
""", unsafe_allow_html=True)

# ─── Upload form ──────────────────────────────────────────────────────────────
with st.container():
    col_up, col_bank = st.columns([3, 1])

    with col_bank:
        st.markdown("#### 🏦 Bank")
        selected_bank_name = st.selectbox(
            "Bank",
            options=BANK_DISPLAY_OPTIONS,
            index=0,
            label_visibility="collapsed",
            key="upload_bank_select",
        )
        st.caption("Choose 'Auto Detect' to detect automatically.")

        st.markdown("#### ⚙️ Options")
        auto_categorize = st.checkbox("Auto-categorize transactions", value=True)
        skip_duplicates = st.checkbox("Skip duplicate files", value=True)

    with col_up:
        # ── Tab switcher: PDF vs CSV ──────────────────────────────────────────
        tab_pdf, tab_csv = st.tabs(["📄 PDF Statements", "📊 CSV Statements"])

        with tab_pdf:
            uploaded_pdf_files = st.file_uploader(
                "Drop PDF bank statements here",
                type=["pdf"],
                accept_multiple_files=True,
                label_visibility="visible",
                key="pdf_uploader",
            )
            if uploaded_pdf_files:
                st.caption(f"✅ {len(uploaded_pdf_files)} PDF file(s) selected")

        with tab_csv:
            uploaded_csv_files = st.file_uploader(
                "Drop CSV bank statements here",
                type=["csv"],
                accept_multiple_files=True,
                label_visibility="visible",
                key="csv_uploader",
                help=(
                    "Supported banks: BOB, ICICI (Simple & Detailed). "
                    "Format is auto-detected from the CSV header row."
                ),
            )
            if uploaded_csv_files:
                st.caption(f"✅ {len(uploaded_csv_files)} CSV file(s) selected")

# collect all uploads
all_files = list(uploaded_pdf_files or []) + list(uploaded_csv_files or [])

# ─── Process button ───────────────────────────────────────────────────────────
if all_files:
    if st.button("🚀 Process Statements", width="stretch", type="primary"):
        bank_code = "AUTO"
        if selected_bank_name != "Auto Detect":
            bank_code = BANK_NAME_TO_CODE.get(selected_bank_name, "OTHER")

        parser = TransactionParser(db)
        results = []

        progress_bar = st.progress(0, text="Processing…")
        status_container = st.container()

        for i, uploaded_file in enumerate(all_files):
            with status_container:
                st.markdown(f"**Processing:** `{uploaded_file.name}`…")

            file_bytes = uploaded_file.read()
            is_csv = uploaded_file.name.lower().endswith(".csv")

            with st.spinner(f"Parsing `{uploaded_file.name}`…"):
                if is_csv:
                    result = parser.process_upload_csv(
                        file_bytes=file_bytes,
                        filename=uploaded_file.name,
                        bank_code=bank_code,
                    )
                else:
                    result = parser.process_upload(
                        file_bytes=file_bytes,
                        filename=uploaded_file.name,
                        bank_code=bank_code,
                    )

            results.append((uploaded_file.name, result, is_csv))
            progress_bar.progress(
                (i + 1) / len(all_files),
                text=f"Processed {i + 1}/{len(all_files)}",
            )
            time.sleep(0.1)

        progress_bar.empty()

        # ── Results summary ──
        st.markdown("---")
        st.markdown("### 📊 Upload Results")

        total_inserted = 0
        total_dupes = 0

        for fname, result, is_csv in results:
            file_type_icon = "📊" if is_csv else "📄"
            is_file_dup = result.duplicates == -1

            if is_file_dup:
                badge_html = status_badge("DUPLICATE FILE", "warning")
                st.markdown(
                    f"{badge_html} {file_type_icon} **{fname}** — already imported previously.",
                    unsafe_allow_html=True,
                )
            elif result.errors and result.inserted == 0:
                badge_html = status_badge("FAILED", "error")
                st.markdown(
                    f"{badge_html} {file_type_icon} **{fname}** "
                    f"(bank: `{result.bank_code}`, strategy: `{result.strategy}`)",
                    unsafe_allow_html=True,
                )

                with st.expander("❌ Errors & Diagnostics — click to debug", expanded=True):
                    for err in result.errors[:5]:
                        st.error(err)

                    if result.debug_info:
                        st.markdown("**📋 Columns extracted from file (what the parser received):**")
                        for j, info in enumerate(result.debug_info):
                            cols = info.get("normalised_columns", [])
                            fmt  = info.get("format", f"Table {j+1}")
                            st.markdown(f"`{fmt}` — {len(cols)} columns: **`{'`, `'.join(cols)}`**")
                        st.markdown("---")
                        if is_csv:
                            st.markdown(
                                "💡 **How to fix:** Make sure your CSV headers match one of the "
                                "supported formats shown above. "
                                "Extra blank columns and summary rows are automatically skipped."
                            )
                        else:
                            st.markdown(
                                "💡 **How to fix:** The bank parser expects specific column names. "
                                "If the columns above don't match, the PDF uses a different layout."
                            )
                    else:
                        if is_csv:
                            st.warning(
                                "Could not detect a known header format in this CSV. "
                                "Check that the file has the correct column headers."
                            )
                        else:
                            st.warning(
                                "No tables could be extracted from this PDF at all. "
                                "The PDF may be image-based (scanned) rather than text-based."
                            )

                    # ── Expected aliases hint ──
                    from banks import get_parser as _get_parser
                    try:
                        _p = _get_parser(result.bank_code)
                        with st.expander("🔍 Expected column aliases for this bank", expanded=False):
                            st.markdown(f"**Bank:** `{result.bank_code}`")
                            st.markdown(f"- **Date cols:** `{'`, `'.join(_p.DATE_ALIASES)}`")
                            st.markdown(f"- **Description cols:** `{'`, `'.join(_p.DESCRIPTION_ALIASES)}`")
                            st.markdown(f"- **Debit cols:** `{'`, `'.join(_p.WITHDRAWAL_ALIASES)}`")
                            st.markdown(f"- **Credit cols:** `{'`, `'.join(_p.DEPOSIT_ALIASES)}`")
                            st.markdown(f"- **Balance cols:** `{'`, `'.join(_p.BALANCE_ALIASES)}`")
                    except Exception:
                        pass

            else:
                badge_html = status_badge("SUCCESS", "success")
                file_type_label = "CSV" if is_csv else "PDF"
                st.markdown(
                    f"{badge_html} {file_type_icon} **{fname}** [{file_type_label}] — "
                    f"**{result.inserted:,}** transactions imported "
                    f"(bank: `{result.bank_code}`, strategy: `{result.strategy}`, "
                    f"dupes: {result.duplicates})",
                    unsafe_allow_html=True,
                )
                total_inserted += result.inserted
                total_dupes   += result.duplicates

                if result.errors:
                    with st.expander(f"⚠️ {len(result.errors)} row errors"):
                        for err in result.errors[:20]:
                            st.warning(err)

        # ── Aggregate summary ──
        st.markdown("---")
        c1, c2, c3 = st.columns(3)
        c1.metric("✅ Transactions Imported",  f"{total_inserted:,}")
        c2.metric("🔁 Duplicates Skipped",     f"{total_dupes:,}")
        c3.metric("📄 Files Processed",        f"{len(results)}")

        if total_inserted > 0:
            st.success(
                f"🎉 **{total_inserted:,}** new transactions imported. "
                "Head to the **Dashboard** to explore your data!",
                icon="✅",
            )

# ─── Existing documents table ─────────────────────────────────────────────────
st.markdown("---")
st.markdown("### 📂 Imported Statements")

docs = db.get_documents()
if not docs:
    empty_state("No statements imported yet. Upload your first PDF or CSV above.", "📭")
else:
    for doc in docs:
        status_color = {
            "success":    "🟢",
            "failed":     "🔴",
            "processing": "🟡",
            "pending":    "⚪",
        }.get(doc["status"], "⚪")

        # Detect file type from filename for display
        fname = doc["filename"]
        ftype = "📊 CSV" if fname.lower().endswith(".csv") else "📄 PDF"

        with st.expander(
            f"{status_color} {fname} [{ftype}] — {doc.get('bank_name', doc['bank_code'])} "
            f"({doc.get('row_count', 0):,} rows)",
            expanded=False,
        ):
            col_a, col_b, col_c, col_d = st.columns(4)
            col_a.metric("Status",        doc["status"].upper())
            col_b.metric("Transactions",  f"{doc.get('row_count', 0):,}")
            col_c.metric("Pages",         doc.get("page_count", 0))
            col_d.metric(
                "Date Range",
                f"{(doc.get('date_from') or '?')[:10]} → {(doc.get('date_to') or '?')[:10]}"
            )
            if doc.get("error_message"):
                st.error(f"**Error:** {doc['error_message']}")

            if st.button(f"🗑️ Delete", key=f"del_doc_{doc['id']}"):
                db.delete_document(doc["id"])
                st.success("Document deleted.")
                st.rerun()
