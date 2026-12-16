"""Light Editorial Print design system for the NYC Yellow Taxi dashboard.

Inspired by print data journalism (Financial Times / Our World in Data):
warm newsprint canvas, crisp charcoal ink, 1px hairline rules, Newsreader
serif display type, IBM Plex Sans UI text, and IBM Plex Mono tabular numbers.
"""

from __future__ import annotations

import streamlit as st

INK = {
    "canvas": "#F8F7F4",
    "paper": "#FFFFFF",
    "stone": "#F1EFEA",
    "rule": "#E4E1D9",
    "ink": "#161616",
    "muted": "#5C5952",
    "subtle": "#8A867C",
    "ochre": "#B45309",       # Primary editorial accent (warm amber-ochre)
    "ochre_light": "#D97706",
    "cobalt": "#1D4ED8",      # Secondary series (Spark / Off-Peak)
    "sage": "#15803D",        # Positive / retained
    "brick": "#B91C1C",       # Rejected / memory pressure
    "slate": "#475569",
}

# Warm print sequential ramp (cream -> sand -> ochre -> burnt sienna -> espresso)
HEATMAP_RAMP = ["#F6F3EC", "#FDE6B8", "#F5B951", "#D97706", "#9A3412", "#5C1D0C"]

BOROUGH_INK = {
    "Manhattan": "#B45309",
    "Queens": "#1D4ED8",
    "Brooklyn": "#15803D",
    "Bronx": "#9A3412",
    "Staten Island": "#6D28D9",
    "EWR": "#0F766E",
    "N/A": "#64748B",
    "Unknown": "#94A3B8",
}

EDITORIAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&family=Newsreader:opsz,wght@6..72,500;6..72,600;6..72,700&display=swap');

:root {
  --bg-canvas: #F8F7F4;
  --bg-paper: #FFFFFF;
  --bg-stone: #F1EFEA;
  --border-rule: #E4E1D9;
  --border-strong: #C9C4B8;
  --text-ink: #161616;
  --text-muted: #5C5952;
  --text-subtle: #8A867C;
  --accent-ochre: #B45309;
  --accent-cobalt: #1D4ED8;
  --font-serif: 'Newsreader', Georgia, serif;
  --font-sans: 'IBM Plex Sans', -apple-system, sans-serif;
  --font-mono: 'IBM Plex Mono', monospace;
}

html, body, [class*="css"] {
  font-family: var(--font-sans) !important;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: var(--text-ink);
}

/* Remove Streamlit default chrome */
#MainMenu, footer, [data-testid="stDeployButton"], [data-testid="stToolbar"] {
  visibility: hidden !important;
  height: 0 !important;
}

header[data-testid="stHeader"] {
  background: rgba(248, 247, 244, 0.9) !important;
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border-rule);
  height: 2.5rem !important;
}

[data-testid="stAppViewContainer"] {
  background-color: var(--bg-canvas) !important;
}

[data-testid="stMainBlockContainer"],
.block-container {
  padding-top: 3.1rem !important;
  padding-bottom: 3rem !important;
  padding-left: 2.25rem !important;
  padding-right: 2.25rem !important;
  max-width: 1420px !important;
  width: 100% !important;
}

/* Sidebar: warm editorial stone with clean charcoal chips */
[data-testid="stSidebar"] {
  background-color: var(--bg-stone) !important;
  border-right: 1px solid var(--border-rule) !important;
}

[data-testid="stSidebar"] .block-container {
  padding-top: 1.5rem !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"],
[data-testid="stSidebar"] [data-baseweb="tag"] {
  background-color: #E6E2D8 !important;
  border: 1px solid #D1CCC0 !important;
  color: #161616 !important;
  border-radius: 4px !important;
  font-family: var(--font-mono) !important;
  font-size: 0.74rem !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"] *,
[data-testid="stSidebar"] [data-baseweb="tag"] * {
  color: #161616 !important;
}

[data-testid="stMultiSelect"] [data-baseweb="tag"] svg,
[data-testid="stSidebar"] [data-baseweb="tag"] svg {
  fill: #5C5952 !important;
}

button:focus-visible, [tabindex]:focus-visible, input:focus-visible, select:focus-visible {
  outline: 2px solid var(--accent-ochre) !important;
  outline-offset: 2px !important;
}

/* Editorial Masthead */
.ed-masthead {
  border-bottom: 2px solid var(--text-ink);
  padding-bottom: 14px;
  margin-bottom: 18px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-end;
  gap: 12px;
}

.ed-title {
  font-family: var(--font-serif) !important;
  font-size: clamp(1.9rem, 2.8vw, 2.55rem);
  font-weight: 600;
  line-height: 1.08;
  letter-spacing: -0.025em;
  color: var(--text-ink);
  margin: 0;
}

.ed-deck {
  font-family: var(--font-sans);
  font-size: 0.94rem;
  color: var(--text-muted);
  margin: 6px 0 0 0;
  max-width: 64ch;
  line-height: 1.45;
}

.ed-meta {
  font-family: var(--font-mono);
  font-size: 0.75rem;
  color: var(--text-muted);
  text-align: right;
  line-height: 1.5;
}

.ed-meta b {
  color: var(--text-ink);
  font-weight: 600;
}

/* Tabs: crisp editorial underline navigation */
.stTabs [data-baseweb="tab-list"] {
  gap: 24px;
  background: transparent;
  border-bottom: 1px solid var(--border-rule);
  padding: 0;
  margin-bottom: 20px;
}

.stTabs [data-baseweb="tab"] {
  height: 38px;
  padding: 0 2px !important;
  background: transparent !important;
  border: none !important;
  border-bottom: 2px solid transparent !important;
  border-radius: 0 !important;
  color: var(--text-muted) !important;
  font-family: var(--font-sans) !important;
  font-weight: 500 !important;
  font-size: 0.9rem !important;
  white-space: nowrap;
}

.stTabs [data-baseweb="tab"]:hover {
  color: var(--text-ink) !important;
}

.stTabs [aria-selected="true"] {
  color: var(--text-ink) !important;
  border-bottom: 2px solid var(--accent-ochre) !important;
  font-weight: 600 !important;
}

.stTabs [data-baseweb="tab-highlight"] {
  display: none !important;
}

/* Newspaper Stat Strip (horizontal hairline dividers, zero heavy cards) */
.stat-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 1px solid var(--border-rule);
  border-bottom: 1px solid var(--border-rule);
  background: var(--bg-paper);
  margin-bottom: 24px;
}

@media (max-width: 900px) {
  .stat-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

.stat-cell {
  padding: 16px 20px;
  border-right: 1px solid var(--border-rule);
}

.stat-cell:last-child {
  border-right: none;
}

.stat-label {
  font-family: var(--font-sans);
  font-size: 0.74rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.stat-val {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: clamp(1.4rem, 2.0vw, 1.85rem);
  font-weight: 600;
  color: var(--text-ink);
  line-height: 1.15;
  margin-bottom: 4px;
}

.stat-note {
  font-family: var(--font-sans);
  font-size: 0.78rem;
  color: var(--text-subtle);
  font-variant-numeric: tabular-nums;
}

/* Chart Section Heading */
.chart-head {
  margin: 0 0 8px 0;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--border-rule);
}

.chart-title {
  font-family: var(--font-serif) !important;
  font-size: 1.18rem;
  font-weight: 600;
  color: var(--text-ink);
  margin: 0;
  line-height: 1.25;
}

.chart-sub {
  font-family: var(--font-sans);
  font-size: 0.8rem;
  color: var(--text-muted);
  margin: 2px 0 0 0;
}

/* Editorial Hypothesis Callout */
.stat-callout {
  background: var(--bg-paper);
  border: 1px solid var(--border-rule);
  border-left: 3px solid var(--text-ink);
  padding: 14px 16px;
  margin-bottom: 12px;
}

.stat-callout-title {
  font-family: var(--font-serif);
  font-size: 1.02rem;
  font-weight: 600;
  color: var(--text-ink);
  margin-bottom: 6px;
}

.stat-callout-nums {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 0.78rem;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.stat-callout-nums b {
  color: var(--text-ink);
}

.stat-callout-body {
  font-size: 0.84rem;
  color: var(--text-muted);
  margin: 0;
  line-height: 1.48;
}

/* Sidebar definitions */
.side-notes {
  border-top: 1px solid var(--border-rule);
  padding-top: 12px;
  margin-top: 12px;
  font-size: 0.79rem;
  color: var(--text-muted);
  line-height: 1.5;
}

.side-notes b {
  color: var(--text-ink);
}

/* Editorial Chapter Lead & Driver Takeaway */
.chapter-lead {
  background: var(--bg-paper);
  border: 1px solid var(--border-rule);
  border-top: 3px solid var(--accent-ochre);
  padding: 16px 20px;
  margin-bottom: 18px;
}

.chapter-kicker {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--accent-ochre);
  margin-bottom: 4px;
}

.chapter-q {
  font-family: var(--font-serif) !important;
  font-size: 1.38rem;
  font-weight: 600;
  color: var(--text-ink);
  margin: 0 0 6px 0;
  line-height: 1.22;
}

.chapter-summary {
  font-size: 0.9rem;
  color: var(--text-muted);
  margin: 0;
  max-width: 78ch;
  line-height: 1.5;
}

.takeaway-box {
  background: #F4F1EA;
  border: 1px solid var(--border-rule);
  border-left: 3px solid var(--accent-ochre);
  padding: 13px 16px;
  margin-top: 16px;
  margin-bottom: 8px;
}

.takeaway-label {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--accent-ochre);
  margin-bottom: 4px;
}

.takeaway-body {
  font-size: 0.88rem;
  color: var(--text-ink);
  margin: 0;
  line-height: 1.48;
}

/* Paper frame around deck.gl map & echarts */
[data-testid="stDeckGlJsonChart"] {
  border: 1px solid var(--border-rule);
  background: var(--bg-paper);
}
</style>
"""


def inject_editorial_theme() -> None:
    st.markdown(EDITORIAL_CSS, unsafe_allow_html=True)


def render_masthead(months_count: int, boroughs_count: int, window_opt: str) -> None:
    html = (
        '<header class="ed-masthead">'
        '<div>'
        '<h1 class="ed-title">When and Where Should an NYC Taxi Driver Work?</h1>'
        '<p class="ed-deck">'
        'Most drivers chase busy Manhattan rush-hour crowds, but 19.6 million trips from 2024 show traffic slows cabs to 8.5 mph and cuts pay per minute. Airports pay 23% more per hour.'
        '</p>'
        '</div>'
        '<div class="ed-meta" aria-live="polite">'
        f'<b>{months_count}</b> months · <b>{boroughs_count}</b> boroughs<br/>'
        f'Window: <b>{window_opt}</b>'
        '</div>'
        '</header>'
    )
    st.markdown(html, unsafe_allow_html=True)


def render_chapter_lead(step: str, question: str, summary: str) -> None:
    html = (
        '<div class="chapter-lead">'
        f'<div class="chapter-kicker">{step}</div>'
        f'<h2 class="chapter-q">{question}</h2>'
        f'<p class="chapter-summary">{summary}</p>'
        '</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def render_takeaway(label: str, body: str) -> None:
    html = (
        '<div class="takeaway-box">'
        f'<div class="takeaway-label">{label}</div>'
        f'<p class="takeaway-body">{body}</p>'
        '</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def render_stat_strip(items: list[dict]) -> None:
    cells = []
    for item in items:
        cells.append(
            '<div class="stat-cell">'
            f'<div class="stat-label">{item["label"]}</div>'
            f'<div class="stat-val">{item["value"]}</div>'
            f'<div class="stat-note">{item["sub"]}</div>'
            '</div>'
        )
    st.markdown(f'<div class="stat-strip">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_chart_head(title: str, sub: str = "") -> None:
    sub_html = f'<p class="chart-sub">{sub}</p>' if sub else ""
    st.markdown(
        f'<div class="chart-head"><h2 class="chart-title">{title}</h2>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def base_echarts_option() -> dict:
    """Shared crisp print-editorial ECharts defaults."""
    return {
        "backgroundColor": INK["paper"],
        "textStyle": {"fontFamily": "IBM Plex Sans, sans-serif", "color": INK["ink"]},
        "animationDuration": 420,
        "animationEasing": "cubicOut",
        "tooltip": {
            "backgroundColor": "#FFFFFF",
            "borderColor": "#D1CCC0",
            "borderWidth": 1,
            "textStyle": {"color": "#161616", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 12},
            "extraCssText": "box-shadow: 0 4px 14px rgba(0,0,0,0.08);",
        },
    }
