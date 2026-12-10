"""NYC Transit Telemetry design system for the Streamlit dashboard.

Implements semantic HSL tokens, Google Fonts (Bricolage Grotesque, DM Sans,
JetBrains Mono), accessible focus rings, concentric radii, tabular-nums KPI
cards, editorial verdict cards, and a unified Plotly dark-asphalt chart theme.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

# Canonical semantic palette (matching CSS custom properties)
COLORS = {
    "canvas": "#0D0E11",
    "surface": "#14161B",
    "surface_2": "#1B1E25",
    "text": "#F3F4F6",
    "text_muted": "#9CA3AF",
    "grid": "rgba(255, 255, 255, 0.06)",
    "taxi": "#F7B500",        # Hero NYC Taxi Medallion Amber
    "taxi_soft": "#FDE047",
    "spark": "#38BDF8",       # Secondary signal cyan (Distributed PySpark)
    "pandas": "#F7B500",      # Hero amber (Conventional Pandas)
    "emerald": "#22C55E",
    "crimson": "#EF4444",
    "slate": "#64748B",
}

# Custom NYC Taxi Amber-to-Ember sequential scale for choropleth & heatmaps
TAXI_COLORSCALE = [
    [0.00, "#171920"],
    [0.20, "#3A2B0E"],
    [0.45, "#8A5A00"],
    [0.72, "#D99200"],
    [0.90, "#F7B500"],
    [1.00, "#FFF1B8"],
]

BOROUGH_COLORS = {
    "Manhattan": "#F7B500",
    "Queens": "#38BDF8",
    "Brooklyn": "#22C55E",
    "Bronx": "#FB923C",
    "Staten Island": "#A78BFA",
    "EWR": "#F472B6",
    "N/A": "#64748B",
    "Unknown": "#475569",
}

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@500;600;700&family=DM+Sans:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  --bg-canvas: hsl(225, 13%, 6%);
  --bg-surface: hsl(223, 15%, 9%);
  --bg-surface-2: hsl(222, 15%, 13%);
  --border-subtle: rgba(255, 255, 255, 0.08);
  --border-accent: rgba(247, 181, 0, 0.34);
  --text-primary: hsl(220, 14%, 96%);
  --text-secondary: hsl(218, 11%, 65%);
  --text-muted: hsl(220, 9%, 48%);
  --accent-taxi: #F7B500;
  --accent-signal: #38BDF8;
  --accent-emerald: #22C55E;
  --accent-crimson: #EF4444;
  --font-display: 'Bricolage Grotesque', sans-serif;
  --font-body: 'DM Sans', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
  --radius-outer: 14px;
  --radius-inner: 8px;
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --shadow-card: 0 1px 2px rgba(0, 0, 0, 0.32), 0 4px 12px rgba(0, 0, 0, 0.24);
  --shadow-hover: 0 2px 6px rgba(0, 0, 0, 0.4), 0 10px 24px rgba(0, 0, 0, 0.32);
}

html, body, [class*="css"] {
  font-family: var(--font-body) !important;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  color: var(--text-primary);
}

h1, h2, h3, h4 {
  font-family: var(--font-display) !important;
  text-wrap: balance;
  letter-spacing: -0.02em;
}

p, li {
  text-wrap: pretty;
}

/* Clean up Streamlit chrome */
#MainMenu, footer, [data-testid="stDeployButton"], [data-testid="stToolbar"] {
  visibility: hidden !important;
  height: 0 !important;
}

header[data-testid="stHeader"] {
  background: rgba(13, 14, 17, 0.85) !important;
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border-subtle);
  height: 2.75rem !important;
}

/* Main canvas subtle architectural grid texture */
[data-testid="stAppViewContainer"] {
  background-color: var(--bg-canvas) !important;
  background-image:
    radial-gradient(circle at 12% 0%, rgba(247, 181, 0, 0.06), transparent 42%),
    linear-gradient(rgba(255, 255, 255, 0.018) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.018) 1px, transparent 1px);
  background-size: 100% 100%, 32px 32px, 32px 32px;
}

.block-container {
  padding-top: 3.6rem !important;
  padding-bottom: 3rem !important;
  max-width: 1440px !important;
}

/* Sidebar styling */
[data-testid="stSidebar"] {
  background-color: #101216 !important;
  border-right: 1px solid var(--border-subtle) !important;
}

[data-testid="stSidebar"] .block-container {
  padding-top: 1.5rem !important;
}

/* Multiselect pills: crisp dark amber-tinted chips with WCAG AA+ contrast */
[data-testid="stMultiSelect"] [data-baseweb="tag"],
[data-testid="stSidebar"] [data-baseweb="tag"] {
  background-color: #252116 !important;
  border: 1px solid rgba(247, 181, 0, 0.45) !important;
  color: #FDE68A !important;
  border-radius: 6px !important;
  font-family: var(--font-mono) !important;
  font-size: 0.75rem !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"] *,
[data-testid="stSidebar"] [data-baseweb="tag"] * {
  color: #FDE68A !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"] svg,
[data-testid="stSidebar"] [data-baseweb="tag"] svg {
  fill: #F7B500 !important;
}

/* Accessible focus rings */
button:focus-visible, [tabindex]:focus-visible, input:focus-visible, select:focus-visible {
  outline: 2px solid var(--accent-taxi) !important;
  outline-offset: 2px !important;
}

/* Tabs: refined transit-signage bar, no scroll overflow */
.stTabs [data-baseweb="tab-list"] {
  gap: 6px;
  background-color: var(--bg-surface);
  padding: 5px;
  border-radius: 12px;
  border: 1px solid var(--border-subtle);
  margin-bottom: 1.25rem;
}

.stTabs [data-baseweb="tab"] {
  height: 40px;
  padding: 0 16px !important;
  border-radius: var(--radius-inner) !important;
  color: var(--text-secondary) !important;
  font-family: var(--font-body) !important;
  font-weight: 500 !important;
  font-size: 0.88rem !important;
  transition: background-color 140ms var(--ease-out), color 140ms var(--ease-out);
  white-space: nowrap;
}

.stTabs [data-baseweb="tab"]:hover {
  color: var(--text-primary) !important;
  background-color: rgba(255, 255, 255, 0.04) !important;
}

.stTabs [aria-selected="true"] {
  background-color: rgba(247, 181, 0, 0.14) !important;
  color: var(--accent-taxi) !important;
  border: 1px solid rgba(247, 181, 0, 0.35) !important;
  font-weight: 600 !important;
}

.stTabs [data-baseweb="tab-highlight"] {
  display: none !important;
}

/* Masthead */
.masthead {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-end;
  gap: 16px;
  padding-bottom: 18px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--border-subtle);
}

.masthead-kicker {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--accent-taxi);
  background: rgba(247, 181, 0, 0.1);
  border: 1px solid rgba(247, 181, 0, 0.28);
  padding: 4px 10px;
  border-radius: 999px;
  margin-bottom: 10px;
}

.masthead-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent-taxi);
  display: inline-block;
}

.masthead-title {
  font-family: var(--font-display);
  font-size: clamp(1.75rem, 2.6vw, 2.35rem);
  font-weight: 700;
  line-height: 1.12;
  color: var(--text-primary);
  margin: 0;
}

.masthead-sub {
  font-size: 0.92rem;
  color: var(--text-secondary);
  margin: 6px 0 0 0;
  max-width: 64ch;
}

.scope-pill {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  color: var(--text-secondary);
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  padding: 8px 14px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  gap: 10px;
}

.scope-pill strong {
  color: var(--text-primary);
  font-weight: 600;
}

/* KPI Grid & Cards */
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 22px;
}

@media (max-width: 960px) {
  .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

.kpi-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-top: 2px solid var(--card-accent, var(--accent-taxi));
  border-radius: var(--radius-outer);
  padding: 16px 18px;
  box-shadow: var(--shadow-card);
  transition: transform 160ms var(--ease-out), box-shadow 160ms var(--ease-out), border-color 160ms var(--ease-out);
  animation: cardEnter 280ms var(--ease-out) both;
}

.kpi-card:nth-child(2) { animation-delay: 45ms; }
.kpi-card:nth-child(3) { animation-delay: 90ms; }
.kpi-card:nth-child(4) { animation-delay: 135ms; }

@media (hover: hover) and (pointer: fine) {
  .kpi-card:hover {
    transform: translateY(-2px);
    box-shadow: var(--shadow-hover);
    border-color: rgba(255, 255, 255, 0.14);
  }
}

.kpi-label {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--text-secondary);
  margin-bottom: 8px;
}

.kpi-value {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: clamp(1.45rem, 2.1vw, 1.95rem);
  font-weight: 600;
  line-height: 1.15;
  color: var(--text-primary);
  margin-bottom: 6px;
}

.kpi-sub {
  font-size: 0.78rem;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

/* Section Headers */
.sec-header {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 4px 0 10px 0;
}

.sec-title {
  font-family: var(--font-display);
  font-size: 1.08rem;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0;
  word-break: normal;
  overflow-wrap: normal;
}

.sec-meta {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.06em;
}

/* Verdict / Hypothesis Cards */
.verdict-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-left: 3px solid var(--accent-taxi);
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 14px;
  box-shadow: var(--shadow-card);
}

.verdict-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}

.verdict-title {
  font-family: var(--font-display);
  font-size: 0.98rem;
  font-weight: 600;
  color: var(--text-primary);
}

.badge-reject {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: #4ADE80;
  background: rgba(34, 197, 94, 0.12);
  border: 1px solid rgba(34, 197, 94, 0.3);
  padding: 3px 8px;
  border-radius: 6px;
  white-space: nowrap;
}

.verdict-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 0.78rem;
  color: var(--text-secondary);
  margin: 8px 0;
}

.verdict-stats b {
  color: var(--text-primary);
}

.verdict-note {
  font-size: 0.84rem;
  color: var(--text-secondary);
  margin: 6px 0 0 0;
  line-height: 1.5;
}

/* Sidebar glossary card */
.sidebar-ref {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 12px 14px;
  font-size: 0.8rem;
  color: var(--text-secondary);
  line-height: 1.5;
}

.sidebar-ref-title {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--accent-taxi);
  margin-bottom: 8px;
  font-weight: 600;
}

.sidebar-ref b {
  color: var(--text-primary);
}

/* Plotly chart container elevation */
[data-testid="stPlotlyChart"] {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-outer);
  padding: 8px 8px 4px 8px;
  box-shadow: var(--shadow-card);
}

@keyframes cardEnter {
  from { opacity: 0; transform: translateY(6px); }
  to   { opacity: 1; transform: translateY(0); }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
</style>
"""


def inject_theme() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_masthead(months_count: int, boroughs_count: int, window_opt: str) -> None:
    html = (
        '<header class="masthead">'
        '<div>'
        '<div class="masthead-kicker"><span class="masthead-dot"></span>NYC TLC · H1 2024 TELEMETRY</div>'
        '<h1 class="masthead-title">Yellow Taxi Big Data Analytics</h1>'
        '<p class="masthead-sub">'
        'Medallion lakehouse pipeline over 20.33M trip records — distributed Apache Spark processing, '
        'inferential statistics, and Pandas vs. Spark scaling benchmarks.'
        '</p>'
        '</div>'
        f'<div class="scope-pill" aria-live="polite"><span>SCOPE</span>'
        f'<strong>{months_count} mo</strong> · <strong>{boroughs_count} boroughs</strong> · <strong>{window_opt}</strong>'
        '</div>'
        '</header>'
    )
    st.markdown(html, unsafe_allow_html=True)


def render_kpi_row(items: list[dict]) -> None:
    cards = []
    for item in items:
        accent = item.get("accent", COLORS["taxi"])
        cards.append(
            f'<div class="kpi-card" style="--card-accent: {accent};">'
            f'<div class="kpi-label">{item["label"]}</div>'
            f'<div class="kpi-value">{item["value"]}</div>'
            f'<div class="kpi-sub">{item["sub"]}</div>'
            '</div>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_section_header(title: str, meta: str = "") -> None:
    meta_html = f'<span class="sec-meta">{meta}</span>' if meta else ""
    st.markdown(
        f'<div class="sec-header"><h2 class="sec-title">{title}</h2>{meta_html}</div>',
        unsafe_allow_html=True,
    )


def style_plotly(fig: go.Figure, height: int = 420, margin: dict | None = None) -> go.Figure:
    """Apply the unified dark-asphalt telemetry theme to any Plotly figure."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=height,
        margin=margin or dict(l=16, r=16, t=24, b=16),
        font=dict(family="DM Sans, sans-serif", size=12, color=COLORS["text"]),
        hoverlabel=dict(
            bgcolor="#1B1E25",
            bordercolor="rgba(247, 181, 0, 0.45)",
            font=dict(family="JetBrains Mono, monospace", size=12, color=COLORS["text"]),
        ),
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            borderwidth=0,
            font=dict(size=11, color=COLORS["text_muted"]),
        ),
    )
    fig.update_xaxes(
        gridcolor=COLORS["grid"],
        zerolinecolor=COLORS["grid"],
        tickfont=dict(family="JetBrains Mono, monospace", size=11, color=COLORS["text_muted"]),
        title_font=dict(size=12, color=COLORS["text_muted"]),
    )
    fig.update_yaxes(
        gridcolor=COLORS["grid"],
        zerolinecolor=COLORS["grid"],
        tickfont=dict(family="JetBrains Mono, monospace", size=11, color=COLORS["text_muted"]),
        title_font=dict(size=12, color=COLORS["text_muted"]),
    )
    return fig
