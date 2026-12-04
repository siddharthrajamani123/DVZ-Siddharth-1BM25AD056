"""
theme.py
--------
UI/UX styling helpers for RAILINSIGHT INDIA.
Inspired by Indian Railways' heritage livery:
- Deep Rail Navy (#0B3C5D)
- Terracotta / Signal Red (#C84B31)
- Warm Brass / Amber (#D97706)
- Clean Slate Surfaces (#F8FAFC)
"""

import streamlit as st

RAIL_PALETTE = {
    "navy": "#0B3C5D",
    "teal": "#0B4F6C",
    "signal_red": "#C84B31",
    "amber": "#D97706",
    "emerald": "#15803D",
    "slate": "#334155",
    "bg_light": "#F8FAFC",
}

STATE_COLORS = {
    "Karnataka": "#0B3C5D",
    "Andhra Pradesh": "#15803D",
    "Tamil Nadu": "#C84B31",
    "Delhi (NCT)": "#D97706",
}


def apply_custom_css() -> None:
    """Inject clean, restrained GIS/analytics CSS into Streamlit."""
    st.markdown(
        """
        <style>
        .main .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }
        .rail-header {
            border-left: 5px solid #C84B31;
            padding: 0.4rem 0 0.4rem 1rem;
            margin-bottom: 1.2rem;
            background: linear-gradient(90deg, #F1F5F9 0%, #FFFFFF 100%);
            border-radius: 0 6px 6px 0;
        }
        .rail-header h1, .rail-header h2 {
            margin: 0;
            color: #0B3C5D;
            font-weight: 700;
        }
        .rail-header p {
            margin: 0.2rem 0 0 0;
            color: #475569;
            font-size: 0.95rem;
        }
        .kpi-card {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 3px solid #0B3C5D;
            border-radius: 8px;
            padding: 0.9rem 1rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        }
        .kpi-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #64748B;
            font-weight: 600;
        }
        .kpi-value {
            font-size: 1.65rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0.15rem 0;
        }
        .kpi-sub {
            font-size: 0.78rem;
            color: #475569;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent GIS-style page header."""
    st.markdown(
        f"""
        <div class="rail-header">
            <h2>{title}</h2>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, subtext: str = "") -> None:
    """Render a clean KPI card."""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{subtext}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
