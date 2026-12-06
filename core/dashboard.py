"""
core/dashboard.py — Plotly figure builders for all chart types.
All functions return plotly.graph_objects.Figure objects.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

from core.config import CHART_COLORS, INCOME_COLOR, EXPENSE_COLOR, BALANCE_COLOR, INVESTMENT_COLOR
from core.logger import dashboard_logger as log

# ─── Theme defaults ───────────────────────────────────────────────────────────
_LAYOUT_DEFAULTS = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", color="#94A3B8", size=12),
    margin=dict(l=10, r=10, t=40, b=10),
    legend=dict(bgcolor="rgba(0,0,0,0)", bordercolor="#1E293B"),
    hoverlabel=dict(bgcolor="#1E293B", font_color="#F1F5F9"),
    xaxis=dict(gridcolor="#1E293B", zerolinecolor="#1E293B"),
    yaxis=dict(gridcolor="#1E293B", zerolinecolor="#1E293B"),
)


def _apply_theme(fig: go.Figure, title: str = "") -> go.Figure:
    fig.update_layout(**_LAYOUT_DEFAULTS)
    if title:
        fig.update_layout(title=dict(text=title, font=dict(color="#E2E8F0", size=14)))
    return fig


def empty_chart(message: str = "No data available") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper", yref="paper",
        x=0.5, y=0.5,
        showarrow=False,
        font=dict(size=14, color="#475569"),
    )
    return _apply_theme(fig)


# ─── Monthly income vs expense ────────────────────────────────────────────────

def chart_monthly_income_expense(df: pd.DataFrame) -> go.Figure:
    if df.empty or "period_str" not in df.columns:
        return empty_chart("No monthly data")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Income",
        x=df["period_str"],
        y=df["income"],
        marker_color=INCOME_COLOR,
        opacity=0.9,
    ))
    fig.add_trace(go.Bar(
        name="Expense",
        x=df["period_str"],
        y=df["expense"],
        marker_color=EXPENSE_COLOR,
        opacity=0.9,
    ))
    if "invested" in df.columns and df["invested"].sum() > 0:
        fig.add_trace(go.Bar(
            name="Invested",
            x=df["period_str"],
            y=df["invested"],
            marker_color=INVESTMENT_COLOR,
            opacity=0.9,
        ))
    if "investment_return" in df.columns and df["investment_return"].sum() > 0:
        fig.add_trace(go.Bar(
            name="Investment Return",
            x=df["period_str"],
            y=df["investment_return"],
            marker_color="#34D399",
            opacity=0.9,
        ))
    fig.update_layout(barmode="group")
    return _apply_theme(fig, "Monthly Income vs Expense")


# ─── Running balance ──────────────────────────────────────────────────────────

def chart_running_balance(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No balance data")

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["date"],
        y=df["balance"],
        mode="lines",
        name="Balance",
        line=dict(color=BALANCE_COLOR, width=2.5),
        fill="tozeroy",
        fillcolor="rgba(99,102,241,0.13)",
    ))
    return _apply_theme(fig, "Running Balance")


def chart_bank_balances(df: pd.DataFrame) -> go.Figure:
    if df.empty or "balance" not in df.columns:
        return empty_chart("No bank balance data")

    fig = go.Figure(go.Pie(
        labels=df["bank_name"],
        values=df["balance"],
        hole=0.58,
        sort=False,
        marker=dict(colors=CHART_COLORS, line=dict(color="#111925", width=2)),
        textinfo="label+percent",
        hovertemplate="<b>%{label}</b><br>Balance: ₹%{value:,.2f}<extra></extra>",
    ))
    fig.update_layout(showlegend=False)
    return _apply_theme(fig, "Available Balance by Bank")


# ─── Daily spending ───────────────────────────────────────────────────────────

def chart_daily_spending(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No spending data")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=df["date"],
        y=df["amount"],
        name="Daily Spend",
        marker_color=EXPENSE_COLOR,
        opacity=0.8,
    ))
    return _apply_theme(fig, "Daily Spending")


# ─── Category pie chart ───────────────────────────────────────────────────────

def chart_category_pie(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No category data")

    fig = go.Figure(go.Pie(
        labels=df["category"],
        values=df["amount"],
        hole=0.5,
        marker=dict(colors=CHART_COLORS),
        textfont=dict(color="#E2E8F0"),
    ))
    fig.update_traces(textposition="outside", textinfo="percent+label")
    return _apply_theme(fig, "Spending by Category")


# ─── Category bar chart ───────────────────────────────────────────────────────

def chart_category_bar(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No category data")

    df_sorted = df.sort_values("amount", ascending=True).tail(15)
    fig = go.Figure(go.Bar(
        x=df_sorted["amount"],
        y=df_sorted["category"],
        orientation="h",
        marker=dict(
            color=df_sorted["amount"],
            colorscale=[[0, "#6366F1"], [1, "#EC4899"]],
        ),
    ))
    return _apply_theme(fig, "Category Breakdown")


# ─── Top merchants ────────────────────────────────────────────────────────────

def chart_top_merchants(df: pd.DataFrame, n: int = 10) -> go.Figure:
    if df.empty:
        return empty_chart("No merchant data")

    top = df.head(n).sort_values("total", ascending=True)
    fig = go.Figure(go.Bar(
        x=top["total"],
        y=top["description"],
        orientation="h",
        marker_color=CHART_COLORS[0],
        opacity=0.9,
    ))
    return _apply_theme(fig, f"Top {n} Merchants")


# ─── Income vs Expense trend ──────────────────────────────────────────────────

def chart_income_vs_expense(df: pd.DataFrame) -> go.Figure:
    if df.empty or "period_str" not in df.columns:
        return empty_chart("No data")

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["period_str"],
        y=df["income"],
        name="Income",
        mode="lines+markers",
        line=dict(color=INCOME_COLOR, width=2),
        marker=dict(size=6),
    ))
    fig.add_trace(go.Scatter(
        x=df["period_str"],
        y=df["expense"],
        name="Expense",
        mode="lines+markers",
        line=dict(color=EXPENSE_COLOR, width=2, dash="dot"),
        marker=dict(size=6),
    ))
    if "invested" in df.columns and df["invested"].sum() > 0:
        fig.add_trace(go.Scatter(
            x=df["period_str"],
            y=df["invested"],
            name="Invested",
            mode="lines+markers",
            line=dict(color=INVESTMENT_COLOR, width=2, dash="dash"),
            marker=dict(size=6),
        ))
    if "investment_return" in df.columns and df["investment_return"].sum() > 0:
        fig.add_trace(go.Scatter(
            x=df["period_str"],
            y=df["investment_return"],
            name="Investment Return",
            mode="lines+markers",
            line=dict(color="#34D399", width=2, dash="dash"),
            marker=dict(size=6),
        ))
    return _apply_theme(fig, "Income vs Expense Trend")


# ─── Yearly expense ───────────────────────────────────────────────────────────

def chart_yearly_expense(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No yearly data")

    fig = go.Figure(go.Bar(
        x=df["year"].astype(str),
        y=df["amount"],
        marker=dict(color=CHART_COLORS, colorscale=None),
    ))
    return _apply_theme(fig, "Yearly Expenses")


def chart_yearly_flow(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No yearly flow data")

    fig = go.Figure()
    for column, label, color in [
        ("income", "Income", INCOME_COLOR),
        ("expense", "Expense", EXPENSE_COLOR),
        ("invested", "Invested", INVESTMENT_COLOR),
        ("investment_return", "Investment Return", "#34D399"),
    ]:
        fig.add_trace(go.Bar(
            name=label,
            x=df["financial_year"],
            y=df[column],
            marker_color=color,
        ))
    fig.add_trace(go.Scatter(
        name="Net Savings",
        x=df["financial_year"],
        y=df["net_savings"],
        mode="lines+markers",
        line=dict(color="#6366F1", width=3),
        marker=dict(size=8),
    ))
    fig.update_layout(barmode="group")
    return _apply_theme(fig, "Yearly Income, Expenses & Investment Flow")


# ─── Weekday spending ─────────────────────────────────────────────────────────

def chart_weekday_spending(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No data")

    fig = go.Figure(go.Bar(
        x=df["weekday"].astype(str),
        y=df["average"],
        marker_color=CHART_COLORS[2],
        opacity=0.9,
    ))
    return _apply_theme(fig, "Avg Spending by Weekday")


# ─── Weekly spending ──────────────────────────────────────────────────────────

def chart_weekly_spending(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return empty_chart("No weekly data")

    fig = go.Figure(go.Scatter(
        x=df["week"],
        y=df["amount"],
        mode="lines+markers",
        line=dict(color=CHART_COLORS[4], width=2),
        fill="tozeroy",
        fillcolor="rgba(245,158,11,0.13)",
    ))
    return _apply_theme(fig, "Weekly Spending")


# ─── Cash flow chart ──────────────────────────────────────────────────────────

def chart_cashflow(df: pd.DataFrame) -> go.Figure:
    if df.empty or "net" not in df.columns:
        return empty_chart("No cashflow data")

    colors = [INCOME_COLOR if v >= 0 else EXPENSE_COLOR for v in df["net"]]
    fig = go.Figure(go.Bar(
        x=df["period_str"],
        y=df["net"],
        marker_color=colors,
        name="Net Cashflow",
    ))
    fig.add_hline(y=0, line_width=1, line_color="#475569")
    return _apply_theme(fig, "Monthly Cashflow")


# ─── Spending heatmap ─────────────────────────────────────────────────────────

def chart_spending_heatmap(pivot: pd.DataFrame) -> go.Figure:
    if pivot.empty:
        return empty_chart("No heatmap data")

    fig = go.Figure(go.Heatmap(
        z=pivot.values,
        x=pivot.columns.tolist(),
        y=pivot.index.tolist(),
        colorscale=[[0, "#0F0F1A"], [0.5, "#6366F1"], [1, "#EC4899"]],
        showscale=True,
    ))
    fig.update_layout(yaxis_title="Day of Month", xaxis_title="Month")
    return _apply_theme(fig, "Spending Heatmap")


# ─── Category donut with color ────────────────────────────────────────────────

def chart_category_donut_colored(
    df: pd.DataFrame,
    colors: Optional[List[str]] = None,
) -> go.Figure:
    if df.empty:
        return empty_chart("No data")

    fig = go.Figure(go.Pie(
        labels=df["category"],
        values=df["amount"],
        hole=0.6,
        marker=dict(colors=colors or CHART_COLORS),
    ))
    fig.update_traces(textposition="outside", textinfo="percent")
    return _apply_theme(fig, "Category Split")
