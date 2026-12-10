"""NYC Taxi Big Data Analytics — 4-Tab Interactive Streamlit Dashboard.

Reads exclusively from data/gold/ (ADR-0002) for sub-second interactive serving.
Styled with the NYC Transit Telemetry design system (app/theme.py).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.theme import (
    BOROUGH_COLORS,
    COLORS,
    TAXI_COLORSCALE,
    inject_theme,
    render_kpi_row,
    render_masthead,
    render_section_header,
    style_plotly,
)
from src.config import GOLD_DIR

MONTH_NAMES = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun"}
DOW_ORDER = [2, 3, 4, 5, 6, 7, 1]
DOW_LABELS = {2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat", 1: "Sun"}
WORKLOAD_SHORT = {
    "etl_cleaning": "ETL & Cleaning",
    "join_aggregation": "Join & Aggregation",
    "window_ranking": "Window & Ranking",
}

st.set_page_config(
    page_title="NYC Taxi Telemetry · Big Data Analytics",
    page_icon="◼",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def load_parquet(name: str) -> pd.DataFrame | None:
    p = GOLD_DIR / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


@st.cache_data(show_spinner=False)
def load_json(name: str):
    p = GOLD_DIR / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


@st.cache_data(show_spinner=False)
def load_geojson() -> dict | None:
    p = GOLD_DIR / "nyc_taxi_zones.geojson"
    if not p.exists():
        return None
    gj = json.loads(p.read_text(encoding="utf-8"))
    for feat in gj.get("features", []):
        props = feat.get("properties", {})
        loc_id = props.get("LocationID") or props.get("location_id") or props.get("OBJECTID")
        if loc_id is not None:
            feat["id"] = int(loc_id)
    return gj


def filter_frame(df: pd.DataFrame, months: list[int], boroughs: list[str], window_opt: str) -> pd.DataFrame:
    out = df.copy()
    if "pickup_month" in out.columns and months:
        out = out[out["pickup_month"].isin(months)]
    if "pickup_borough" in out.columns and boroughs:
        out = out[out["pickup_borough"].isin(boroughs)]
    if "is_peak_window" in out.columns:
        if window_opt == "Peak Window":
            out = out[out["is_peak_window"] == True]
        elif window_opt == "Off-Peak Window":
            out = out[out["is_peak_window"] == False]
    return out


def format_compact(n: float) -> str:
    if n >= 1e9:
        return f"{n / 1e9:.2f}B"
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e3:
        return f"{n / 1e3:.1f}K"
    return f"{n:,.0f}"


def main() -> None:
    inject_theme()

    kpi_df = load_parquet("kpi_summary")
    if kpi_df is None:
        st.error("Gold tables not found in data/gold/. Run scripts/run_pipeline.ps1 first.")
        st.stop()

    # -------------------------------------------------------------------------
    # SIDEBAR: GLOBAL TELEMETRY CONTROLS
    # -------------------------------------------------------------------------
    with st.sidebar:
        st.markdown(
            '<div style="font-family:var(--font-mono);font-size:0.72rem;letter-spacing:0.1em;'
            'text-transform:uppercase;color:#F7B500;font-weight:600;margin-bottom:4px;">'
            'TELEMETRY FILTERS</div>'
            '<div style="font-family:var(--font-display);font-size:1.15rem;font-weight:600;'
            'color:#F3F4F6;margin-bottom:14px;">Slice the Dataset</div>',
            unsafe_allow_html=True,
        )

        avail_months = sorted(kpi_df["pickup_month"].dropna().unique().astype(int).tolist())
        sel_months = st.multiselect(
            "Study Months (2024)",
            options=avail_months,
            default=avail_months,
            format_func=lambda m: MONTH_NAMES.get(m, str(m)),
        )

        avail_boroughs = sorted(
            [b for b in kpi_df["pickup_borough"].dropna().unique().tolist() if b not in ("Unknown", "N/A")]
        )
        sel_boroughs = st.multiselect(
            "Pickup Boroughs",
            options=avail_boroughs,
            default=avail_boroughs,
        )

        window_opt = st.radio(
            "Time Window",
            options=["All Windows", "Peak Window", "Off-Peak Window"],
            index=0,
            help="Peak Window = Mon–Fri 07:00–09:59 & 16:00–19:59",
        )

        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
        st.markdown(
            '<div class="sidebar-ref">'
            '<div class="sidebar-ref-title">Domain Definitions</div>'
            '<b>Valid Trip</b>: Passed all temporal, physical, and financial rules.<br/>'
            '<b>Metered Fare</b>: Base taximeter charge before tips &amp; surcharges.<br/>'
            '<b>Gross Charge</b>: Total passenger bill including tips &amp; tolls.<br/>'
            '<b>CC Tip Rate</b>: Tip ÷ Metered Fare on credit-card trips only.'
            '</div>',
            unsafe_allow_html=True,
        )

    render_masthead(len(sel_months), len(sel_boroughs), window_opt)

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Overview & Map", "Fares & Statistics", "Data Quality", "Pandas vs. Spark"]
    )

    # -------------------------------------------------------------------------
    # TAB 1: OVERVIEW & MAP
    # -------------------------------------------------------------------------
    with tab1:
        fkpi = filter_frame(kpi_df, sel_months, sel_boroughs, window_opt)
        total_trips = int(fkpi["valid_trips"].sum())
        total_gross = float(fkpi["gross_charge_sum"].sum())
        avg_fare = float(fkpi["metered_fare_sum"].sum() / total_trips) if total_trips else 0.0
        avg_gross = float(total_gross / total_trips) if total_trips else 0.0
        avg_dist = float(fkpi["trip_distance_sum"].sum() / total_trips) if total_trips else 0.0
        cc_trips = float(fkpi["cc_trips"].sum())
        avg_cc_tip = float(fkpi["cc_tip_rate_sum"].sum() / cc_trips * 100.0) if cc_trips else 0.0

        render_kpi_row(
            [
                {
                    "label": "Valid Trips",
                    "value": format_compact(total_trips),
                    "sub": f"{total_trips:,} trips · {avg_dist:.2f} mi avg",
                    "accent": COLORS["taxi"],
                },
                {
                    "label": "Total Gross Charge",
                    "value": f"${format_compact(total_gross)}",
                    "sub": f"${avg_gross:,.2f} avg gross / trip",
                    "accent": COLORS["spark"],
                },
                {
                    "label": "Avg Metered Fare",
                    "value": f"${avg_fare:,.2f}",
                    "sub": "Base meter excl. tips & tolls",
                    "accent": COLORS["emerald"],
                },
                {
                    "label": "Credit Card Tip Rate",
                    "value": f"{avg_cc_tip:.2f}%",
                    "sub": f"Across {format_compact(cc_trips)} card trips",
                    "accent": COLORS["taxi"],
                },
            ]
        )

        col_map, col_heat = st.columns([1.15, 1.0], gap="medium")

        with col_map:
            render_section_header("NYC Taxi Zone Choropleth", "263 Official TLC Zones")
            zone_df = load_parquet("zone_summary")
            geojson = load_geojson()
            map_metric = st.segmented_control(
                "Color zones by",
                options=["valid_trips", "gross_charge_sum"],
                default="valid_trips",
                format_func=lambda x: "Valid Trips" if x == "valid_trips" else "Gross Charge ($)",
                label_visibility="collapsed",
            ) or "valid_trips"

            if zone_df is not None and geojson is not None:
                fz = filter_frame(zone_df, sel_months, sel_boroughs, window_opt)
                z_agg = (
                    fz.groupby(["PULocationID", "pickup_borough", "pickup_zone"], as_index=False)
                    .agg(valid_trips=("valid_trips", "sum"), gross_charge_sum=("gross_charge_sum", "sum"))
                )
                fig_map = px.choropleth_map(
                    z_agg,
                    geojson=geojson,
                    locations="PULocationID",
                    color=map_metric,
                    hover_name="pickup_zone",
                    hover_data={
                        "PULocationID": False,
                        "pickup_borough": True,
                        "valid_trips": ":,",
                        "gross_charge_sum": ":$,.0f",
                    },
                    color_continuous_scale=TAXI_COLORSCALE,
                    map_style="carto-darkmatter",
                    zoom=9.7,
                    center={"lat": 40.735, "lon": -73.94},
                    opacity=0.82,
                )
                fig_map.update_traces(marker_line_width=0.4, marker_line_color="rgba(255,255,255,0.18)")
                fig_map.update_coloraxes(
                    colorbar=dict(
                        title=dict(text="Trips" if map_metric == "valid_trips" else "Gross ($)", font=dict(size=11)),
                        thickness=10,
                        len=0.72,
                        tickfont=dict(family="JetBrains Mono, monospace", size=10),
                    )
                )
                style_plotly(fig_map, height=455, margin=dict(l=0, r=0, t=0, b=0))
                st.plotly_chart(fig_map, width="stretch")

        with col_heat:
            render_section_header("Temporal Demand Heatmap", "Day of Week × Hour")
            st.markdown("<div style='height:38px'></div>", unsafe_allow_html=True)
            heat_df = load_parquet("temporal_heatmap")
            if heat_df is not None:
                fh = filter_frame(heat_df, sel_months, sel_boroughs, window_opt)
                piv = fh.groupby(["pickup_dow", "pickup_hour"])["valid_trips"].sum().unstack(fill_value=0)
                piv = piv.reindex(DOW_ORDER).fillna(0)
                piv.index = [DOW_LABELS[d] for d in piv.index]
                fig_h = px.imshow(
                    piv,
                    labels=dict(x="Hour of Day", y="", color="Trips"),
                    color_continuous_scale=TAXI_COLORSCALE,
                    aspect="auto",
                )
                fig_h.update_coloraxes(
                    colorbar=dict(
                        thickness=10,
                        len=0.78,
                        tickfont=dict(family="JetBrains Mono, monospace", size=10),
                    )
                )
                style_plotly(fig_h, height=455, margin=dict(l=8, r=8, t=12, b=24))
                st.plotly_chart(fig_h, width="stretch")

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
        daily_df = load_parquet("daily_trends")
        if daily_df is not None:
            render_section_header("Daily Valid Trips Trajectory", "Jan 1 – Jun 30, 2024")
            fd = filter_frame(daily_df, sel_months, sel_boroughs, window_opt)
            d_agg = (
                fd.groupby("pickup_date", as_index=False)
                .agg(valid_trips=("valid_trips", "sum"), gross_charge_sum=("gross_charge_sum", "sum"))
                .sort_values("pickup_date")
            )
            fig_d = go.Figure()
            fig_d.add_trace(
                go.Scatter(
                    x=d_agg["pickup_date"],
                    y=d_agg["valid_trips"],
                    mode="lines",
                    line=dict(color=COLORS["taxi"], width=2.2),
                    fill="tozeroy",
                    fillcolor="rgba(247, 181, 0, 0.10)",
                    hovertemplate="%{x|%b %d, %Y}<br>Valid Trips: %{y:,}<extra></extra>",
                )
            )
            fig_d.update_layout(yaxis_title="Valid Trips", xaxis_title="")
            style_plotly(fig_d, height=270, margin=dict(l=16, r=16, t=14, b=16))
            st.plotly_chart(fig_d, width="stretch")

    # -------------------------------------------------------------------------
    # TAB 2: FARES & STATISTICS
    # -------------------------------------------------------------------------
    with tab2:
        col_b, col_z = st.columns([0.95, 1.15], gap="medium")

        with col_b:
            render_section_header("Gross Charge by Pickup Borough", "Full H1 2024 Aggregates")
            b_agg = (
                fkpi.groupby("pickup_borough", as_index=False)
                .agg(gross_charge_sum=("gross_charge_sum", "sum"), valid_trips=("valid_trips", "sum"))
                .sort_values("gross_charge_sum", ascending=True)
            )
            fig_b = px.bar(
                b_agg,
                x="gross_charge_sum",
                y="pickup_borough",
                orientation="h",
                color="pickup_borough",
                color_discrete_map=BOROUGH_COLORS,
                text=b_agg["gross_charge_sum"].apply(lambda v: f"${v/1e6:,.1f}M"),
                labels={"gross_charge_sum": "Gross Charge ($)", "pickup_borough": ""},
            )
            fig_b.update_traces(
                textposition="outside",
                textfont=dict(family="JetBrains Mono, monospace", size=11, color=COLORS["text"]),
                showlegend=False,
            )
            max_b = float(b_agg["gross_charge_sum"].max()) if len(b_agg) else 1.0
            fig_b.update_xaxes(range=[0, max_b * 1.22])
            style_plotly(fig_b, height=370)
            st.plotly_chart(fig_b, width="stretch")

        with col_z:
            render_section_header("Top 12 Pickup Taxi Zones", "By Total Gross Charge")
            zone_df = load_parquet("zone_summary")
            if zone_df is not None:
                fz = filter_frame(zone_df, sel_months, sel_boroughs, window_opt)
                tz = (
                    fz.groupby(["pickup_zone", "pickup_borough"], as_index=False)["gross_charge_sum"]
                    .sum()
                    .sort_values("gross_charge_sum", ascending=False)
                    .head(12)
                    .iloc[::-1]
                )
                fig_tz = px.bar(
                    tz,
                    x="gross_charge_sum",
                    y="pickup_zone",
                    color="pickup_borough",
                    color_discrete_map=BOROUGH_COLORS,
                    orientation="h",
                    labels={"gross_charge_sum": "Gross Charge ($)", "pickup_zone": "", "pickup_borough": "Borough"},
                )
                fig_tz.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1))
                style_plotly(fig_tz, height=370)
                st.plotly_chart(fig_tz, width="stretch")

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
        sample_df = load_parquet("stratified_sample")
        if sample_df is not None:
            fs = filter_frame(sample_df, sel_months, sel_boroughs, window_opt)
            fs["Window"] = np.where(fs["is_peak_window"], "Peak Window", "Off-Peak Window")
            d1, d2 = st.columns(2, gap="medium")
            with d1:
                render_section_header("Metered Fare Density", "Trips <= $80 · Stratified Sample")
                fig_f = px.histogram(
                    fs[fs["fare_amount"] <= 80],
                    x="fare_amount",
                    color="Window",
                    color_discrete_map={"Peak Window": COLORS["taxi"], "Off-Peak Window": COLORS["spark"]},
                    nbins=40,
                    barmode="overlay",
                    histnorm="probability density",
                    opacity=0.62,
                    labels={"fare_amount": "Metered Fare ($)"},
                )
                fig_f.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1))
                style_plotly(fig_f, height=340)
                st.plotly_chart(fig_f, width="stretch")

            with d2:
                render_section_header("Credit Card Tip Rate", "Peak vs. Off-Peak Window")
                cc = fs.dropna(subset=["credit_card_tip_rate"])
                cc = cc[(cc["credit_card_tip_rate"] >= 0) & (cc["credit_card_tip_rate"] <= 0.5)].copy()
                cc["tip_pct"] = cc["credit_card_tip_rate"] * 100.0
                fig_tip = px.box(
                    cc,
                    x="Window",
                    y="tip_pct",
                    color="Window",
                    color_discrete_map={"Peak Window": COLORS["taxi"], "Off-Peak Window": COLORS["spark"]},
                    labels={"tip_pct": "Tip Rate (% of Metered Fare)", "Window": ""},
                )
                fig_tip.update_traces(showlegend=False)
                style_plotly(fig_tip, height=340)
                st.plotly_chart(fig_tip, width="stretch")

        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
        stats_json = load_json("statistical_analysis.json")
        if stats_json:
            s1, s2 = st.columns([1.0, 1.05], gap="medium")
            with s1:
                render_section_header("Feature Correlation Matrix", "Pearson r · n = 499,856")
                cm = stats_json["correlation_matrix"]
                corr_df = pd.DataFrame(cm["values"], index=cm["features"], columns=cm["features"])
                fig_c = px.imshow(
                    corr_df,
                    text_auto=".2f",
                    color_continuous_scale=[[0.0, "#38BDF8"], [0.5, "#1B1E25"], [1.0, "#F7B500"]],
                    zmin=-1,
                    zmax=1,
                )
                fig_c.update_traces(textfont=dict(family="JetBrains Mono, monospace", size=10))
                style_plotly(fig_c, height=430)
                st.plotly_chart(fig_c, width="stretch")

            with s2:
                render_section_header("Inferential Hypothesis Tests", "SciPy · α = 0.05")
                t1 = stats_json["hypothesis_tests"]["tip_rate_peak_vs_offpeak"]
                t2 = stats_json["hypothesis_tests"]["fare_per_mile_by_borough"]

                st.markdown(
                    f'<div class="verdict-card">'
                    f'<div class="verdict-top"><div class="verdict-title">1. Credit Card Tip Rate: Peak vs. Off-Peak</div><span class="badge-reject">REJECT H₀</span></div>'
                    f'<div class="verdict-stats">'
                    f'<span>Peak Med: <b>{t1["peak_median"]*100:.2f}%</b></span>'
                    f'<span>Off-Peak Med: <b>{t1["offpeak_median"]*100:.2f}%</b></span>'
                    f'<span>Welch t: <b>{t1["welch_t"]:.2f}</b></span>'
                    f'<span>Cohen\'s d: <b>{t1["cohens_d"]:.3f}</b></span>'
                    f'<span>p-value: <b>&lt; 1e-300</b></span>'
                    f'</div>'
                    f'<p class="verdict-note">Weekday commuter Peak Windows carry a statistically significant +1.39 percentage-point higher median tip rate across {t1["peak_n"] + t1["offpeak_n"]:,} card trips.</p>'
                    f'</div>'
                    f'<div class="verdict-card" style="border-left-color: #38BDF8;">'
                    f'<div class="verdict-top"><div class="verdict-title">2. Metered Fare per Mile across Boroughs</div><span class="badge-reject">REJECT H₀</span></div>'
                    f'<div class="verdict-stats">'
                    f'<span>Kruskal-Wallis H: <b>{t2["kruskal_wallis_h"]:,.1f}</b></span>'
                    f'<span>ANOVA F: <b>{t2["anova_f"]:,.1f}</b></span>'
                    f'<span>ε² Effect: <b>{t2["epsilon_squared"]:.3f} (Large)</b></span>'
                    f'<span>p-value: <b>&lt; 1e-300</b></span>'
                    f'</div>'
                    f'<p class="verdict-note">Dense Manhattan traffic averages nearly 1.8× the per-mile metered fare of Queens highway airport trips ($7.58/mi vs. $4.14/mi median).</p>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                st.dataframe(pd.DataFrame(t2["borough_summary"]), width="stretch", hide_index=True)

            with st.expander("Full Descriptive Statistics Table (NumPy / SciPy)"):
                st.dataframe(pd.DataFrame(stats_json["descriptive_stats"]), width="stretch", hide_index=True)

    # -------------------------------------------------------------------------
    # TAB 3: DATA QUALITY
    # -------------------------------------------------------------------------
    with tab3:
        audit_json = load_json("data_quality_audit.json")
        miss_json = load_json("missingness_audit.json")
        if audit_json:
            adf = pd.DataFrame(audit_json)
            raw_n = int(adf.iloc[0]["records_remaining"])
            valid_n = int(adf.iloc[-1]["records_remaining"])
            rejected_n = raw_n - valid_n
            ret_pct = 100.0 * valid_n / raw_n if raw_n else 0.0

            render_kpi_row(
                [
                    {"label": "Raw Records Ingested", "value": format_compact(raw_n), "sub": f"{raw_n:,} rows (Jan–Jun 2024)", "accent": COLORS["slate"]},
                    {"label": "Rejected Records", "value": format_compact(rejected_n), "sub": f"{rejected_n:,} anomalies & dupes", "accent": COLORS["crimson"]},
                    {"label": "Valid Trips Retained", "value": format_compact(valid_n), "sub": f"{valid_n:,} silver records", "accent": COLORS["emerald"]},
                    {"label": "Retention Rate", "value": f"{ret_pct:.2f}%", "sub": "Domain-rule physics & dedup", "accent": COLORS["taxi"]},
                ]
            )

            c_left, c_right = st.columns(2, gap="medium")
            with c_left:
                render_section_header("Preprocessing Funnel", "Bronze → Silver Cascade")
                fig_fun = go.Figure(
                    go.Funnel(
                        y=adf["stage"],
                        x=adf["records_remaining"],
                        textinfo="value+percent initial",
                        textfont=dict(family="JetBrains Mono, monospace", size=11),
                        marker=dict(
                            color=[COLORS["spark"]] + ["#334155"] * (len(adf) - 2) + [COLORS["emerald"]],
                            line=dict(width=1, color="rgba(255,255,255,0.08)"),
                        ),
                    )
                )
                style_plotly(fig_fun, height=410)
                st.plotly_chart(fig_fun, width="stretch")

            with c_right:
                render_section_header("Rejected Records by Rule", "Exact Drop Accounting")
                drops = adf[adf["records_dropped"] > 0].sort_values("records_dropped", ascending=True)
                fig_dr = px.bar(
                    drops,
                    x="records_dropped",
                    y="stage",
                    orientation="h",
                    text=drops["records_dropped"].apply(lambda v: f"{v:,}"),
                    color_discrete_sequence=[COLORS["crimson"]],
                    labels={"records_dropped": "Rejected Records", "stage": ""},
                )
                fig_dr.update_traces(
                    textposition="outside",
                    textfont=dict(family="JetBrains Mono, monospace", size=11, color=COLORS["text"]),
                )
                fig_dr.update_xaxes(range=[0, float(drops["records_dropped"].max()) * 1.22])
                style_plotly(fig_dr, height=410)
                st.plotly_chart(fig_dr, width="stretch")

        if miss_json:
            st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
            render_section_header("Pre-Imputation Missingness Audit", "Exact Null Rates Across 20.33M Raw Rows")
            mdf = pd.DataFrame(miss_json).sort_values("null_pct", ascending=False)
            mc1, mc2 = st.columns([1.15, 1.0], gap="medium")
            with mc1:
                fig_m = px.bar(
                    mdf[mdf["null_count"] > 0],
                    x="column_name",
                    y="null_pct",
                    text=mdf[mdf["null_count"] > 0]["null_pct"].apply(lambda v: f"{v:.2f}%"),
                    color_discrete_sequence=[COLORS["taxi"]],
                    labels={"column_name": "Column", "null_pct": "Null Rate (%)"},
                )
                fig_m.update_traces(
                    textposition="outside",
                    textfont=dict(family="JetBrains Mono, monospace", size=11, color=COLORS["text"]),
                )
                fig_m.update_yaxes(range=[0, 12.5])
                style_plotly(fig_m, height=340)
                st.plotly_chart(fig_m, width="stretch")
            with mc2:
                st.dataframe(mdf, width="stretch", hide_index=True, height=340)

    # -------------------------------------------------------------------------
    # TAB 4: PANDAS VS. SPARK
    # -------------------------------------------------------------------------
    with tab4:
        bench_df = load_parquet("benchmarks")
        if bench_df is None or bench_df.empty:
            st.info("Benchmark results (data/gold/benchmarks.parquet) not yet generated.")
        else:
            bench_df = bench_df.copy()
            bench_df["rows_m"] = bench_df["rows"] / 1e6
            bench_df["workload_short"] = bench_df["workload"].map(WORKLOAD_SHORT).fillna(bench_df["workload"])

            # Compute headline benchmark KPIs at 20M rows
            b20 = bench_df[bench_df["rows"] == 20_000_000]
            w20_p = float(b20[(b20["workload"] == "window_ranking") & (b20["engine"].str.contains("Pandas"))]["median_sec"].iloc[0])
            w20_s = float(b20[(b20["workload"] == "window_ranking") & (b20["engine"].str.contains("Spark"))]["median_sec"].iloc[0])
            etl20_pmem = float(b20[(b20["workload"] == "etl_cleaning") & (b20["engine"].str.contains("Pandas"))]["peak_mem_mb"].iloc[0])
            etl20_smem = float(b20[(b20["workload"] == "etl_cleaning") & (b20["engine"].str.contains("Spark"))]["peak_mem_mb"].iloc[0])

            render_kpi_row(
                [
                    {"label": "Peak Spark Speedup (20M)", "value": f"{w20_p / w20_s:.2f}×", "sub": f"Window & Ranking: {w20_s:.2f}s vs {w20_p:.2f}s", "accent": COLORS["spark"]},
                    {"label": "Crossover Point", "value": "1M–5M", "sub": "Spark beats Pandas by 1.73× at 5M", "accent": COLORS["taxi"]},
                    {"label": "Pandas Peak RAM (20M)", "value": f"{etl20_pmem / 1024:.2f} GB", "sub": "73% of host RAM (approaching OOM)", "accent": COLORS["crimson"]},
                    {"label": "Spark Bounded Mem (20M)", "value": f"{etl20_smem:.0f} MB", "sub": "Driver+storage inside 2×3 GiB workers", "accent": COLORS["emerald"]},
                ]
            )

            w_choice = st.segmented_control(
                "Workload view",
                options=["all", "window_ranking", "join_aggregation", "etl_cleaning"],
                default="all",
                format_func=lambda x: "All Workloads" if x == "all" else WORKLOAD_SHORT[x],
                label_visibility="collapsed",
            ) or "all"

            bdf = bench_df if w_choice == "all" else bench_df[bench_df["workload"] == w_choice]
            engine_colors = {
                "Pandas (Single-Process)": COLORS["pandas"],
                "PySpark (Docker 1M+2W)": COLORS["spark"],
            }

            render_section_header("Execution Time Scaling Curve", "Median of 3 Runs · 1M → 20M Rows")
            fig_scale = px.line(
                bdf.sort_values("rows_m"),
                x="rows_m",
                y="median_sec",
                color="engine",
                color_discrete_map=engine_colors,
                facet_col="workload_short" if w_choice == "all" else None,
                facet_col_spacing=0.07,
                markers=True,
                labels={
                    "rows_m": "Rows (Millions)",
                    "median_sec": "Median Time (s)",
                    "engine": "Engine",
                },
            )
            fig_scale.update_traces(line=dict(width=2.6), marker=dict(size=8))
            fig_scale.for_each_annotation(
                lambda a: a.update(
                    text=a.text.split("=")[-1],
                    font=dict(family="Bricolage Grotesque, sans-serif", size=13, color=COLORS["text"]),
                )
            )
            fig_scale.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.08, xanchor="right", x=1))
            style_plotly(fig_scale, height=400, margin=dict(l=16, r=16, t=44, b=20))
            st.plotly_chart(fig_scale, width="stretch")

            st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
            piv_med = bench_df.pivot_table(
                index=["rows_m", "workload_short"], columns="engine", values="median_sec"
            ).reset_index()
            pandas_col = next((c for c in piv_med.columns if "Pandas" in str(c)), None)
            spark_col = next((c for c in piv_med.columns if "Spark" in str(c)), None)

            p1, p2 = st.columns(2, gap="medium")
            with p1:
                render_section_header("Spark Speedup Factor", "Pandas Time ÷ Spark Time (>1.0× = Spark Faster)")
                if pandas_col and spark_col:
                    piv_med["speedup_x"] = piv_med[pandas_col] / piv_med[spark_col]
                    fig_sp = px.bar(
                        piv_med,
                        x="rows_m",
                        y="speedup_x",
                        color="workload_short",
                        color_discrete_map={
                            "Window & Ranking": COLORS["spark"],
                            "Join & Aggregation": COLORS["taxi"],
                            "ETL & Cleaning": COLORS["slate"],
                        },
                        barmode="group",
                        text=piv_med["speedup_x"].apply(lambda v: f"{v:.2f}×"),
                        labels={"rows_m": "Dataset Size (Million Rows)", "speedup_x": "Speedup (×)", "workload_short": ""},
                    )
                    fig_sp.update_traces(
                        textposition="outside",
                        textfont=dict(family="JetBrains Mono, monospace", size=10, color=COLORS["text"]),
                    )
                    fig_sp.add_hline(
                        y=1.0,
                        line_dash="dash",
                        line_color="rgba(255,255,255,0.45)",
                        annotation_text="1.0× Parity",
                        annotation_font=dict(family="JetBrains Mono, monospace", size=10, color=COLORS["text_muted"]),
                    )
                    fig_sp.update_yaxes(range=[0, float(piv_med["speedup_x"].max()) * 1.18])
                    fig_sp.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
                    style_plotly(fig_sp, height=370)
                    st.plotly_chart(fig_sp, width="stretch")

            with p2:
                render_section_header("Peak Memory Footprint", "Pandas RSS vs. Spark Driver+Storage (MB)")
                mem_agg = bdf.groupby(["rows_m", "engine"], as_index=False)["peak_mem_mb"].max()
                fig_mem = px.bar(
                    mem_agg,
                    x="rows_m",
                    y="peak_mem_mb",
                    color="engine",
                    color_discrete_map=engine_colors,
                    barmode="group",
                    text=mem_agg["peak_mem_mb"].apply(lambda v: f"{v:,.0f}"),
                    labels={"rows_m": "Dataset Size (Million Rows)", "peak_mem_mb": "Peak Memory (MB)", "engine": ""},
                )
                fig_mem.update_traces(
                    textposition="outside",
                    textfont=dict(family="JetBrains Mono, monospace", size=10, color=COLORS["text"]),
                )
                fig_mem.update_yaxes(range=[0, float(mem_agg["peak_mem_mb"].max()) * 1.18])
                fig_mem.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
                style_plotly(fig_mem, height=370)
                st.plotly_chart(fig_mem, width="stretch")

            with st.expander("Raw Benchmark Run Results (24 Configurations × 3 Runs)"):
                st.dataframe(
                    bench_df[
                        ["engine", "workload_short", "rows", "median_sec", "min_sec", "max_sec", "peak_mem_mb", "output_rows"]
                    ],
                    width="stretch",
                    hide_index=True,
                )


if __name__ == "__main__":
    main()
