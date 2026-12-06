"""utils/ui_helpers.py — Reusable Streamlit UI components and helpers."""
from __future__ import annotations

import streamlit as st
from typing import Any, Dict, List, Optional

from utils.amount_utils import format_amount, humanize_amount
from core.config import settings


def metric_card(
    label: str,
    value: str,
    delta: Optional[str] = None,
    icon: str = "📊",
    color: str = "#6366F1",
    help_text: str = "",
) -> None:
    """Render a styled KPI metric card."""
    delta_html = (
        f'<p style="color:#10B981;font-size:0.75rem;margin:0;">{delta}</p>'
        if delta else ""
    )
    st.markdown(
        f"""
        <div style="
            background: #151E2B;
            border: 1px solid #293548;
            border-left: 3px solid {color};
            border-radius: 8px;
            padding: 1rem 1.1rem;
            height: 100%;
        ">
            <p style="color:#9AA8BA;font-size:0.75rem;margin:0 0 6px 0;letter-spacing:0.04em;">
                {label}
            </p>
            <p style="color:#F1F5F9;font-size:1.45rem;font-weight:650;margin:0;">
                {value}
            </p>
            {delta_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str = "", icon: str = "") -> None:
    """Render a consistent page header."""
    st.markdown(
        f"""
        <div style="margin-bottom:1.25rem;padding-bottom:0.9rem;border-bottom:1px solid #293548;">
            <h1 style="
                color:#F1F5F9;
                font-size:1.65rem;font-weight:650;
                margin:0;padding:0;
            ">{icon} {title}</h1>
            {'<p style="color:#9AA8BA;font-size:0.88rem;margin:5px 0 0 0;">'+subtitle+'</p>' if subtitle else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def apply_global_styles() -> None:
    """Apply consistent, restrained styling across Streamlit pages."""
    st.markdown("""
    <style>
    html, body, [class*="css"] {
        font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
    }
    section[data-testid="stSidebar"] {
        background: #111925 !important;
        border-right: 1px solid #293548;
    }
    .stButton > button {
        background: #27364B !important;
        color: #E5EDF7 !important;
        border: 1px solid #3A4B63 !important;
        border-radius: 7px !important;
        box-shadow: none !important;
        font-weight: 550 !important;
        transition: background-color 0.15s ease, border-color 0.15s ease !important;
    }
    .stButton > button:hover {
        background: #33465F !important;
        border-color: #607995 !important;
        transform: none !important;
        box-shadow: none !important;
    }
    button[data-testid="stBaseButton-primary"] {
        background: #315E91 !important;
        border-color: #4778AF !important;
        color: #FFFFFF !important;
    }
    button[data-testid="stBaseButton-primary"]:hover {
        background: #3A6FA8 !important;
    }
    [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
        border: 1px solid #293548 !important;
        border-radius: 8px !important;
        overflow: hidden;
    }
    div[data-testid="stExpander"] details,
    .streamlit-expanderHeader {
        border-color: #293548 !important;
        border-radius: 8px !important;
    }
    .stTextInput input, .stNumberInput input, .stDateInput input,
    .stTextArea textarea {
        border-radius: 7px !important;
    }
    .format-card, .col-card, .txn-row, .edit-panel {
        background: #151E2B !important;
        border: 1px solid #293548 !important;
        border-radius: 8px !important;
        box-shadow: none !important;
    }
    .format-card .badge {
        background: #27364B !important;
        border-radius: 5px !important;
    }
    ::-webkit-scrollbar { width: 7px; height: 7px; }
    ::-webkit-scrollbar-track { background: #111925; }
    ::-webkit-scrollbar-thumb { background: #3A4B63; border-radius: 4px; }
    </style>
    """, unsafe_allow_html=True)


def status_badge(text: str, status: str = "info") -> str:
    """Return HTML for a status badge."""
    colors = {
        "success": ("#22C55E", "#052E16"),
        "error":   ("#EF4444", "#450A0A"),
        "warning": ("#F59E0B", "#451A03"),
        "info":    ("#6366F1", "#1E1B4B"),
        "pending": ("#64748B", "#0F172A"),
    }
    fg, bg = colors.get(status, colors["info"])
    return (
        f'<span style="background:{bg};color:{fg};border:1px solid {fg}44;'
        f'border-radius:999px;padding:2px 10px;font-size:0.72rem;font-weight:600;">'
        f'{text}</span>'
    )


def empty_state(message: str, icon: str = "📭") -> None:
    """Display an empty state message."""
    st.markdown(
        f"""
        <div style="
            text-align:center;padding:4rem 2rem;
            color:#475569;border:2px dashed #1E293B;
            border-radius:16px;margin:2rem 0;
        ">
            <div style="font-size:3rem;margin-bottom:1rem;">{icon}</div>
            <p style="font-size:1rem;margin:0;">{message}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_inr(amount: float, short: bool = False) -> str:
    """Format amount using configured currency symbol."""
    sym = st.session_state.get("currency_symbol", settings.currency_symbol)
    if short:
        return humanize_amount(amount, sym)
    return format_amount(amount, sym)


def init_session_state(defaults: Dict[str, Any]) -> None:
    """Initialize session state keys with defaults if not set."""
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def section_divider(label: str = "") -> None:
    if label:
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:1rem;margin:1.5rem 0;">'
            f'<div style="flex:1;height:1px;background:#1E293B;"></div>'
            f'<span style="color:#475569;font-size:0.75rem;white-space:nowrap;">{label}</span>'
            f'<div style="flex:1;height:1px;background:#1E293B;"></div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<hr style="border-color:#1E293B;margin:1.5rem 0;">', unsafe_allow_html=True)
