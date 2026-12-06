"""
core/export.py — Export transactions to Excel, CSV, and PDF (with charts).
"""

from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go

from core.config import EXPORTS_DIR, settings
from core.logger import get_logger

log = get_logger("export")


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# ─── CSV Export ───────────────────────────────────────────────────────────────

def export_csv(transactions: List[Dict], filename: Optional[str] = None) -> bytes:
    """Export transactions to CSV bytes."""
    df = _prepare_export_df(transactions)
    buf = io.BytesIO()
    df.to_csv(buf, index=False, encoding="utf-8-sig")
    buf.seek(0)
    return buf.read()


# ─── Excel Export ─────────────────────────────────────────────────────────────

def export_excel(
    transactions: List[Dict],
    figures: Optional[Dict[str, go.Figure]] = None,
    filename: Optional[str] = None,
) -> bytes:
    """
    Export transactions to Excel (.xlsx) with:
    - Sheet 1: Transactions table
    - Sheet 2: Summary statistics
    - Sheet 3+: Charts as images (requires kaleido)
    """
    df = _prepare_export_df(transactions)

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        # ── Sheet 1: Transactions ──
        df.to_excel(writer, sheet_name="Transactions", index=False)
        ws = writer.sheets["Transactions"]
        _style_excel_sheet(ws)

        # ── Sheet 2: Summary ──
        summary_data = _build_summary(df)
        pd.DataFrame(summary_data).to_excel(
            writer, sheet_name="Summary", index=False
        )
        _style_excel_sheet(writer.sheets["Summary"])

        # ── Sheet 3: Category Summary ──
        if "category_name" in df.columns:
            cat_summary = (
                df.groupby("category_name")[["withdrawal", "deposit"]]
                .sum()
                .reset_index()
                .rename(columns={"category_name": "Category", "withdrawal": "Total Expense", "deposit": "Total Income"})
            )
            cat_summary.to_excel(writer, sheet_name="By Category", index=False)
            _style_excel_sheet(writer.sheets["By Category"])

        # ── Sheet 4+: Charts ──
        if figures:
            try:
                import kaleido  # noqa
                for sheet_name, fig in figures.items():
                    img_bytes = fig.to_image(format="png", width=900, height=500, scale=2)
                    img_buf = io.BytesIO(img_bytes)

                    safe_name = sheet_name[:31]  # Excel sheet name limit
                    ws_chart = writer.book.create_sheet(safe_name)
                    from openpyxl.drawing.image import Image as XLImage
                    xl_img = XLImage(img_buf)
                    ws_chart.add_image(xl_img, "A1")
            except Exception as exc:
                log.warning("Chart export skipped: %s", exc)

    buf.seek(0)
    return buf.read()


# ─── PDF Export ───────────────────────────────────────────────────────────────

def export_pdf(
    transactions: List[Dict],
    figures: Optional[Dict[str, go.Figure]] = None,
    title: str = "Statement Intelligence Report",
) -> bytes:
    """
    Export a PDF report with:
    - Cover page
    - Summary statistics table
    - Charts (PNG embedded via reportlab)
    - Transaction listing (first 500 rows)
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch, cm
    from reportlab.lib import colors
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        Image as RLImage, PageBreak,
    )
    from reportlab.lib.enums import TA_CENTER, TA_LEFT

    df = _prepare_export_df(transactions)
    buf = io.BytesIO()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()
    style_title = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        fontSize=22,
        textColor=colors.HexColor("#6366F1"),
        spaceAfter=12,
        alignment=TA_CENTER,
    )
    style_h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#0F0F1A"),
        spaceBefore=14,
        spaceAfter=6,
    )
    style_normal = styles["Normal"]

    story = []

    # ── Cover ──
    story.append(Spacer(1, 1 * inch))
    story.append(Paragraph(title, style_title))
    story.append(Paragraph(
        f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')}",
        ParagraphStyle("sub", parent=styles["Normal"], alignment=TA_CENTER, textColor=colors.gray),
    ))
    story.append(Paragraph(
        f"Total Transactions: {len(df):,}",
        ParagraphStyle("sub", parent=styles["Normal"], alignment=TA_CENTER),
    ))
    story.append(Spacer(1, 0.5 * inch))

    # ── Summary table ──
    story.append(Paragraph("Summary", style_h2))
    summary_rows = _build_summary(df)
    tbl_data = [["Metric", "Value"]] + [[r["Metric"], r["Value"]] for r in summary_rows]
    tbl = Table(tbl_data, colWidths=[3 * inch, 3 * inch])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0),  colors.HexColor("#6366F1")),
        ("TEXTCOLOR",     (0, 0), (-1, 0),  colors.white),
        ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
        ("ALIGN",         (0, 0), (-1, -1), "LEFT"),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
        ("GRID",          (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("FONTSIZE",      (0, 0), (-1, -1), 10),
        ("PADDING",       (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.3 * inch))

    # ── Charts ──
    if figures:
        story.append(PageBreak())
        story.append(Paragraph("Charts", style_h2))
        try:
            for chart_name, fig in figures.items():
                img_bytes = fig.to_image(format="png", width=900, height=400, scale=2)
                img_buf = io.BytesIO(img_bytes)
                story.append(Paragraph(chart_name, style_h2))
                rl_img = RLImage(img_buf, width=6.5 * inch, height=3 * inch)
                story.append(rl_img)
                story.append(Spacer(1, 0.2 * inch))
        except Exception as exc:
            log.warning("Chart PDF export failed: %s", exc)
            story.append(Paragraph(
                "(Charts unavailable — install kaleido for chart export)",
                style_normal,
            ))

    # ── Transaction table (first 500) ──
    story.append(PageBreak())
    story.append(Paragraph("Transactions (first 500)", style_h2))

    preview = df.head(500)
    preview_cols = ["date", "description", "withdrawal", "deposit", "balance", "category_name"]
    preview_cols = [c for c in preview_cols if c in preview.columns]
    if not preview_cols:
        preview_cols = list(preview.columns)

    if preview_cols:
        tbl_txn_data = [preview_cols] + preview[preview_cols].values.tolist()
        tbl_txn = Table(tbl_txn_data, repeatRows=1)
        tbl_txn.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, 0),  colors.HexColor("#1E293B")),
            ("TEXTCOLOR",     (0, 0), (-1, 0),  colors.white),
            ("FONTNAME",      (0, 0), (-1, 0),  "Helvetica-Bold"),
            ("FONTSIZE",      (0, 0), (-1, -1), 7),
            ("ALIGN",         (0, 0), (-1, -1), "LEFT"),
            ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.HexColor("#F8FAFC"), colors.white]),
            ("GRID",          (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
            ("PADDING",       (0, 0), (-1, -1), 4),
        ]))
        story.append(tbl_txn)
    else:
        story.append(Paragraph("No transaction details available.", style_normal))

    doc.build(story)
    buf.seek(0)
    return buf.read()


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _prepare_export_df(transactions: List[Dict]) -> pd.DataFrame:
    """Convert transaction dicts to a clean export DataFrame."""
    df = pd.DataFrame(transactions)
    if df.empty:
        return df

    # Select and rename columns for export
    export_cols = {
        "date":             "Date",
        "description":      "Description",
        "cheque_number":    "Cheque No",
        "withdrawal":       "Withdrawal",
        "deposit":          "Deposit",
        "balance":          "Balance",
        "reference":        "Reference",
        "transaction_type": "Type",
        "category_name":    "Category",
        "bank_name":        "Bank",
        "notes":            "Remark",
    }
    existing = {k: v for k, v in export_cols.items() if k in df.columns}
    if not existing:
        return df
    df = df[list(existing.keys())].rename(columns=existing)

    # Format date
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.strftime("%d %b %Y")

    # Format amounts
    for col in ["Withdrawal", "Deposit", "Balance"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).round(2)

    return df


def _build_summary(df: pd.DataFrame) -> List[Dict]:
    """Build a list of metric/value dicts for the summary table."""
    rows = []
    sym = settings.currency_symbol

    total_dep = df["Deposit"].sum() if "Deposit" in df.columns else 0
    total_wd  = df["Withdrawal"].sum() if "Withdrawal" in df.columns else 0

    rows.append({"Metric": "Total Transactions",  "Value": f"{len(df):,}"})
    rows.append({"Metric": "Total Deposits",       "Value": f"{sym}{total_dep:,.2f}"})
    rows.append({"Metric": "Total Withdrawals",    "Value": f"{sym}{total_wd:,.2f}"})
    rows.append({"Metric": "Net Cashflow",         "Value": f"{sym}{(total_dep-total_wd):,.2f}"})

    if "Date" in df.columns:
        dates = pd.to_datetime(df["Date"], format="%d %b %Y", errors="coerce").dropna()
        if not dates.empty:
            rows.append({"Metric": "From Date", "Value": dates.min().strftime("%d %b %Y")})
            rows.append({"Metric": "To Date",   "Value": dates.max().strftime("%d %b %Y")})

    return rows


def _style_excel_sheet(ws) -> None:
    """Apply basic styling to an openpyxl worksheet."""
    from openpyxl.styles import Font, PatternFill, Alignment

    header_fill = PatternFill("solid", fgColor="6366F1")
    header_font = Font(bold=True, color="FFFFFF")

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left")

    # Auto-fit columns (approximate)
    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 50)
