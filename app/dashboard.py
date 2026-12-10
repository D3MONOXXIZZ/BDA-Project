"""New York Yellow Taxi Trips — Interactive Analytics Dashboard.

Reads exclusively from data/gold/ (ADR-0002).
Visualizations: 3D WebGL PyDeck (Deck.gl) + Apache ECharts (streamlit-echarts).
Aesthetic: Light Editorial Print (app/theme.py).
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st
from streamlit_echarts import st_echarts

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.theme import (
    BOROUGH_INK,
    HEATMAP_RAMP,
    INK,
    base_echarts_option,
    inject_editorial_theme,
    render_chart_head,
    render_masthead,
    render_stat_strip,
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
    page_title="New York Yellow Taxi Trips (H1 2024)",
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
def load_raw_geojson() -> dict | None:
    p = GOLD_DIR / "nyc_taxi_zones.geojson"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def filter_frame(df: pd.DataFrame, months: list[int], boroughs: list[str], window_opt: str) -> pd.DataFrame:
    out = df.copy()
    if "pickup_month" in out.columns and months:
        out = out[out["pickup_month"].isin(months)]
    if "pickup_borough" in out.columns and boroughs:
        out = out[out["pickup_borough"].isin(boroughs)]
    if "is_peak_window" in out.columns:
        if window_opt == "Peak":
            out = out[out["is_peak_window"] == True]
        elif window_opt == "Off-Peak":
            out = out[out["is_peak_window"] == False]
    return out


def fmt_compact(n: float) -> str:
    if n >= 1e9:
        return f"{n / 1e9:.2f}B"
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e3:
        return f"{n / 1e3:.1f}K"
    return f"{n:,.0f}"


def ramp_rgb(ratio: float) -> list[int]:
    """Interpolate warm editorial ochre-to-burgundy RGBA for 3D PyDeck polygons."""
    r = max(0.0, min(1.0, float(ratio)))
    # Stops: cream -> sand -> amber -> burnt sienna -> deep burgundy
    stops = [
        (0.00, (242, 238, 229, 175)),
        (0.15, (251, 219, 147, 210)),
        (0.40, (230, 152, 34, 225)),
        (0.70, (180, 83, 9, 235)),
        (1.00, (108, 29, 12, 245)),
    ]
    for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
        if r <= p1:
            t = (r - p0) / max(p1 - p0, 1e-9)
            return [int(c0[i] + t * (c1[i] - c0[i])) for i in range(4)]
    return list(stops[-1][1])


def build_pydeck_geojson(base_gj: dict, z_agg: pd.DataFrame, metric: str, extruded: bool) -> pdk.Deck:
    lookup = {}
    for row in z_agg.itertuples(index=False):
        lookup[int(row.PULocationID)] = {
            "zone": str(row.pickup_zone),
            "borough": str(row.pickup_borough),
            "trips": int(row.valid_trips),
            "gross": float(row.gross_charge_sum),
        }

    max_val = float(z_agg[metric].max()) if len(z_agg) and float(z_agg[metric].max()) > 0 else 1.0
    gj = copy.deepcopy(base_gj)

    for feat in gj.get("features", []):
        props = feat.setdefault("properties", {})
        loc_id = int(props.get("location_id") or props.get("LocationID") or props.get("OBJECTID") or -1)
        rec = lookup.get(loc_id)
        if rec:
            val = rec["trips"] if metric == "valid_trips" else rec["gross"]
            # Sqrt scaling makes outer-borough & airport zones readable alongside Midtown
            ratio = (val / max_val) ** 0.5
            props["zone_name"] = rec["zone"]
            props["borough_name"] = rec["borough"]
            props["trips_fmt"] = f"{rec['trips']:,}"
            props["gross_fmt"] = f"${rec['gross'] / 1e6:,.2f}M"
            props["fill_color"] = ramp_rgb(ratio)
            props["elevation"] = round((val / max_val) * 3200.0, 1) if extruded else 0.0
        else:
            props["zone_name"] = str(props.get("zone") or "No trips in filter")
            props["borough_name"] = str(props.get("borough") or "")
            props["trips_fmt"] = "0"
            props["gross_fmt"] = "$0.00M"
            props["fill_color"] = [232, 229, 221, 90]
            props["elevation"] = 0.0

    layer = pdk.Layer(
        "GeoJsonLayer",
        data=gj,
        pickable=True,
        stroked=True,
        filled=True,
        extruded=extruded,
        wireframe=False,
        get_fill_color="properties.fill_color",
        get_line_color=[120, 115, 105, 110],
        line_width_min_pixels=0.6,
        get_elevation="properties.elevation",
        elevation_scale=2.2,
        auto_highlight=True,
        highlight_color=[29, 78, 216, 140],
    )

    view = pdk.ViewState(
        latitude=40.742,
        longitude=-73.955,
        zoom=10.3,
        pitch=50 if extruded else 0,
        bearing=-14 if extruded else 0,
    )

    tooltip = {
        "html": (
            "<div style='font-family:IBM Plex Sans,sans-serif;font-size:12px;'>"
            "<b style='font-size:13px;'>{zone_name}</b><br/>"
            "<span style='color:#666;'>{borough_name}</span><br/>"
            "<span style='font-family:IBM Plex Mono,monospace;'>Trips: <b>{trips_fmt}</b></span><br/>"
            "<span style='font-family:IBM Plex Mono,monospace;'>Gross: <b>{gross_fmt}</b></span>"
            "</div>"
        ),
        "style": {
            "backgroundColor": "#FFFFFF",
            "color": "#161616",
            "border": "1px solid #D1CCC0",
            "boxShadow": "0 4px 12px rgba(0,0,0,0.1)",
            "padding": "8px 10px",
        },
    }

    return pdk.Deck(
        layers=[layer],
        initial_view_state=view,
        map_provider="carto",
        map_style="light",
        tooltip=tooltip,
    )


def main() -> None:
    inject_editorial_theme()

    kpi_df = load_parquet("kpi_summary")
    if kpi_df is None:
        st.error("Gold tables not found in data/gold/. Run scripts/run_pipeline.ps1 first.")
        st.stop()

    # -------------------------------------------------------------------------
    # SIDEBAR
    # -------------------------------------------------------------------------
    with st.sidebar:
        st.markdown(
            '<div style="font-family:var(--font-serif);font-size:1.2rem;font-weight:600;'
            'color:#161616;margin-bottom:12px;">Filters</div>',
            unsafe_allow_html=True,
        )

        avail_months = sorted(kpi_df["pickup_month"].dropna().unique().astype(int).tolist())
        sel_months = st.multiselect(
            "Months (2024)",
            options=avail_months,
            default=avail_months,
            format_func=lambda m: MONTH_NAMES.get(m, str(m)),
        )

        avail_boroughs = sorted(
            [b for b in kpi_df["pickup_borough"].dropna().unique().tolist() if b not in ("Unknown", "N/A")]
        )
        sel_boroughs = st.multiselect(
            "Pickup boroughs",
            options=avail_boroughs,
            default=avail_boroughs,
        )

        window_opt = st.radio(
            "Time of day",
            options=["All", "Peak", "Off-Peak"],
            index=0,
            help="Peak = Mon–Fri 07:00–09:59 and 16:00–19:59",
        )

        st.markdown(
            '<div class="side-notes">'
            '<b>Definitions</b><br/>'
            '<b>Valid Trip</b>: passes date, fare, distance, duration, and speed checks.<br/>'
            '<b>Metered Fare</b>: base meter before tips and surcharges.<br/>'
            '<b>Gross Charge</b>: full amount paid by the passenger.<br/>'
            '<b>CC Tip Rate</b>: tip divided by metered fare on credit-card trips.'
            '</div>',
            unsafe_allow_html=True,
        )

    render_masthead(len(sel_months), len(sel_boroughs), window_opt)

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Overview & 3D Map", "Fares & Statistics", "Data Quality", "Pandas vs. Spark"]
    )

    # -------------------------------------------------------------------------
    # TAB 1: OVERVIEW & 3D MAP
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

        render_stat_strip(
            [
                {"label": "Valid Trips", "value": fmt_compact(total_trips), "sub": f"{total_trips:,} trips · {avg_dist:.2f} mi avg"},
                {"label": "Total Gross Charge", "value": f"${fmt_compact(total_gross)}", "sub": f"${avg_gross:,.2f} mean passenger bill"},
                {"label": "Avg Metered Fare", "value": f"${avg_fare:,.2f}", "sub": "Base meter excl. tips & tolls"},
                {"label": "Credit Card Tip Rate", "value": f"{avg_cc_tip:.2f}%", "sub": f"{fmt_compact(cc_trips)} credit-card trips"},
            ]
        )

        col_map, col_heat = st.columns([1.15, 1.0], gap="large")

        with col_map:
            render_chart_head("Taxi Zone Demand in 3D", "Drag to orbit, scroll to zoom; height and color encode zone totals.")
            c_m1, c_m2 = st.columns([1.3, 1.0])
            with c_m1:
                map_metric = st.segmented_control(
                    "Metric",
                    options=["valid_trips", "gross_charge_sum"],
                    default="valid_trips",
                    format_func=lambda x: "Valid Trips" if x == "valid_trips" else "Gross Charge ($)",
                    label_visibility="collapsed",
                ) or "valid_trips"
            with c_m2:
                is_3d = st.toggle("3D extrusion", value=True)

            zone_df = load_parquet("zone_summary")
            base_gj = load_raw_geojson()
            if zone_df is not None and base_gj is not None:
                fz = filter_frame(zone_df, sel_months, sel_boroughs, window_opt)
                z_agg = (
                    fz.groupby(["PULocationID", "pickup_borough", "pickup_zone"], as_index=False)
                    .agg(valid_trips=("valid_trips", "sum"), gross_charge_sum=("gross_charge_sum", "sum"))
                )
                deck = build_pydeck_geojson(base_gj, z_agg, map_metric, extruded=is_3d)
                st.pydeck_chart(deck, height=450, width="stretch")

        with col_heat:
            render_chart_head("Hourly Demand by Weekday", "Valid trips grouped by day of week and pickup hour.")
            st.markdown("<div style='height:40px'></div>", unsafe_allow_html=True)
            heat_df = load_parquet("temporal_heatmap")
            if heat_df is not None:
                fh = filter_frame(heat_df, sel_months, sel_boroughs, window_opt)
                piv = fh.groupby(["pickup_dow", "pickup_hour"])["valid_trips"].sum().unstack(fill_value=0)
                piv = piv.reindex(DOW_ORDER).fillna(0)
                days = [DOW_LABELS[d] for d in piv.index]
                hours = [f"{h:02d}" for h in range(24)]
                data_pts = []
                max_cell = 1
                for yi, d_idx in enumerate(piv.index):
                    for xi, h in enumerate(range(24)):
                        val = int(piv.loc[d_idx, h]) if h in piv.columns else 0
                        max_cell = max(max_cell, val)
                        data_pts.append([xi, yi, val])

                opt_heat = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "position": "top"},
                    "grid": {"left": 48, "right": 18, "top": 14, "bottom": 78},
                    "xAxis": {
                        "type": "category",
                        "data": hours,
                        "name": "Hour",
                        "nameLocation": "middle",
                        "nameGap": 26,
                        "axisLine": {"lineStyle": {"color": INK["rule"]}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": days,
                        "inverse": True,
                        "axisLine": {"show": False},
                        "axisTick": {"show": False},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 11, "color": INK["ink"]},
                    },
                    "visualMap": {
                        "min": 0,
                        "max": max_cell,
                        "calculable": True,
                        "orient": "horizontal",
                        "left": "center",
                        "bottom": 2,
                        "itemWidth": 12,
                        "itemHeight": 180,
                        "inRange": {"color": HEATMAP_RAMP},
                        "textStyle": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "series": [
                        {
                            "name": "Valid Trips",
                            "type": "heatmap",
                            "data": data_pts,
                            "itemStyle": {"borderColor": "#FFFFFF", "borderWidth": 1.2, "borderRadius": 2},
                            "emphasis": {"itemStyle": {"borderColor": INK["ink"], "borderWidth": 1.5}},
                        }
                    ],
                }
                st_echarts(options=opt_heat, height="450px", key="ec_heatmap")

        st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
        daily_df = load_parquet("daily_trends")
        if daily_df is not None:
            render_chart_head("Daily Valid Trips", "Drag the brush bar underneath to zoom into any week or holiday period.")
            fd = filter_frame(daily_df, sel_months, sel_boroughs, window_opt)
            d_agg = (
                fd.groupby("pickup_date", as_index=False)["valid_trips"]
                .sum()
                .sort_values("pickup_date")
            )
            dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in d_agg["pickup_date"]]
            vals = [int(v) for v in d_agg["valid_trips"]]

            opt_daily = {
                **base_echarts_option(),
                "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis"},
                "grid": {"left": 62, "right": 20, "top": 20, "bottom": 66},
                "xAxis": {
                    "type": "category",
                    "data": dates,
                    "axisLine": {"lineStyle": {"color": INK["rule"]}},
                    "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                },
                "yAxis": {
                    "type": "value",
                    "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                    "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                },
                "dataZoom": [
                    {"type": "inside"},
                    {
                        "type": "slider",
                        "height": 22,
                        "bottom": 10,
                        "borderColor": INK["rule"],
                        "fillerColor": "rgba(180, 83, 9, 0.14)",
                        "handleStyle": {"color": INK["ochre"]},
                    },
                ],
                "series": [
                    {
                        "name": "Valid Trips",
                        "type": "line",
                        "data": vals,
                        "smooth": 0.2,
                        "showSymbol": False,
                        "lineStyle": {"width": 2.2, "color": INK["ochre"]},
                        "areaStyle": {"color": "rgba(180, 83, 9, 0.10)"},
                    }
                ],
            }
            st_echarts(options=opt_daily, height="300px", key="ec_daily")

    # -------------------------------------------------------------------------
    # TAB 2: FARES & STATISTICS
    # -------------------------------------------------------------------------
    with tab2:
        col_b, col_z = st.columns([0.95, 1.15], gap="large")

        with col_b:
            render_chart_head("Gross Charge by Pickup Borough", "Sum of total passenger charges in millions of dollars.")
            b_agg = (
                fkpi.groupby("pickup_borough", as_index=False)["gross_charge_sum"]
                .sum()
                .sort_values("gross_charge_sum", ascending=True)
            )
            b_names = b_agg["pickup_borough"].tolist()
            b_vals = [
                {
                    "value": round(float(v) / 1e6, 2),
                    "itemStyle": {"color": BOROUGH_INK.get(n, INK["slate"]), "borderRadius": [0, 3, 3, 0]},
                }
                for n, v in zip(b_names, b_agg["gross_charge_sum"])
            ]
            opt_b = {
                **base_echarts_option(),
                "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                "grid": {"left": 102, "right": 56, "top": 14, "bottom": 34},
                "xAxis": {
                    "type": "value",
                    "name": "$M",
                    "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                    "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                },
                "yAxis": {
                    "type": "category",
                    "data": b_names,
                    "axisLine": {"lineStyle": {"color": INK["rule"]}},
                    "axisTick": {"show": False},
                    "axisLabel": {"fontSize": 11, "color": INK["ink"]},
                },
                "series": [
                    {
                        "name": "Gross Charge ($M)",
                        "type": "bar",
                        "barMaxWidth": 26,
                        "data": b_vals,
                        "label": {
                            "show": True,
                            "position": "right",
                            "formatter": "${c}M",
                            "fontFamily": "IBM Plex Mono, monospace",
                            "fontSize": 11,
                            "color": INK["ink"],
                        },
                    }
                ],
            }
            st_echarts(options=opt_b, height="360px", key="ec_borough")

        with col_z:
            render_chart_head("Top 12 Pickup Zones", "Airports lead total gross charge despite fewer trips than Midtown.")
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
                z_names = tz["pickup_zone"].tolist()
                z_vals = [
                    {
                        "value": round(float(v) / 1e6, 2),
                        "itemStyle": {"color": BOROUGH_INK.get(b, INK["ochre"]), "borderRadius": [0, 3, 3, 0]},
                    }
                    for v, b in zip(tz["gross_charge_sum"], tz["pickup_borough"])
                ]
                opt_z = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": 185, "right": 56, "top": 14, "bottom": 34},
                    "xAxis": {
                        "type": "value",
                        "name": "$M",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": z_names,
                        "axisLine": {"lineStyle": {"color": INK["rule"]}},
                        "axisTick": {"show": False},
                        "axisLabel": {"fontSize": 11, "color": INK["ink"]},
                    },
                    "series": [
                        {
                            "name": "Gross Charge ($M)",
                            "type": "bar",
                            "barMaxWidth": 18,
                            "data": z_vals,
                            "label": {
                                "show": True,
                                "position": "right",
                                "formatter": "${c}M",
                                "fontFamily": "IBM Plex Mono, monospace",
                                "fontSize": 10,
                                "color": INK["ink"],
                            },
                        }
                    ],
                }
                st_echarts(options=opt_z, height="360px", key="ec_zones")

        st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
        sample_df = load_parquet("stratified_sample")
        if sample_df is not None:
            fs = filter_frame(sample_df, sel_months, sel_boroughs, window_opt)
            d1, d2 = st.columns(2, gap="large")

            with d1:
                render_chart_head("Metered Fare Distribution", "Trips up to $80 across Peak and Off-Peak windows (stratified sample).")
                bins = np.linspace(0, 80, 41)
                peak_f = fs.loc[(fs["is_peak_window"] == True) & (fs["fare_amount"] <= 80), "fare_amount"].to_numpy()
                off_f = fs.loc[(fs["is_peak_window"] == False) & (fs["fare_amount"] <= 80), "fare_amount"].to_numpy()
                p_hist, _ = np.histogram(peak_f, bins=bins, density=True) if len(peak_f) else (np.zeros(40), bins)
                o_hist, _ = np.histogram(off_f, bins=bins, density=True) if len(off_f) else (np.zeros(40), bins)
                bin_labels = [f"${int(b)}" for b in bins[:-1]]

                opt_fare = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis"},
                    "legend": {"top": 6, "right": 12, "textStyle": {"color": INK["muted"], "fontSize": 11}},
                    "grid": {"left": 54, "right": 18, "top": 36, "bottom": 36},
                    "xAxis": {
                        "type": "category",
                        "data": bin_labels,
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"], "interval": 4},
                    },
                    "yAxis": {
                        "type": "value",
                        "name": "Density",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "series": [
                        {
                            "name": "Peak Window",
                            "type": "line",
                            "smooth": 0.3,
                            "showSymbol": False,
                            "data": [round(float(x), 4) for x in p_hist],
                            "lineStyle": {"width": 2.2, "color": INK["ochre"]},
                            "areaStyle": {"color": "rgba(180, 83, 9, 0.14)"},
                        },
                        {
                            "name": "Off-Peak Window",
                            "type": "line",
                            "smooth": 0.3,
                            "showSymbol": False,
                            "data": [round(float(x), 4) for x in o_hist],
                            "lineStyle": {"width": 2.2, "color": INK["cobalt"]},
                            "areaStyle": {"color": "rgba(29, 78, 216, 0.10)"},
                        },
                    ],
                }
                st_echarts(options=opt_fare, height="330px", key="ec_fare_dist")

            with d2:
                render_chart_head("Credit Card Tip Rate Quantiles", "Five-number summary (P5, Q25, Median, Q75, P95) as % of metered fare.")
                cc = fs.dropna(subset=["credit_card_tip_rate"])
                cc = cc[(cc["credit_card_tip_rate"] >= 0) & (cc["credit_card_tip_rate"] <= 0.5)]
                box_data = []
                box_labels = []
                for label, flag in [("Peak Window", True), ("Off-Peak Window", False)]:
                    arr = cc.loc[cc["is_peak_window"] == flag, "credit_card_tip_rate"].to_numpy() * 100.0
                    if len(arr) > 0:
                        q = np.percentile(arr, [5, 25, 50, 75, 95])
                        box_data.append([round(float(v), 2) for v in q])
                        box_labels.append(label)

                opt_box = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "item"},
                    "grid": {"left": 56, "right": 24, "top": 24, "bottom": 36},
                    "xAxis": {
                        "type": "category",
                        "data": box_labels,
                        "axisLine": {"lineStyle": {"color": INK["rule"]}},
                        "axisLabel": {"fontSize": 12, "color": INK["ink"]},
                    },
                    "yAxis": {
                        "type": "value",
                        "name": "Tip %",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "series": [
                        {
                            "name": "CC Tip Rate (%)",
                            "type": "boxplot",
                            "data": box_data,
                            "itemStyle": {
                                "color": "rgba(180, 83, 9, 0.16)",
                                "borderColor": INK["ochre"],
                                "borderWidth": 2,
                            },
                        }
                    ],
                }
                st_echarts(options=opt_box, height="330px", key="ec_tip_box")

        st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
        stats_json = load_json("statistical_analysis.json")
        if stats_json:
            s1, s2 = st.columns([1.0, 1.05], gap="large")

            with s1:
                render_chart_head("Feature Correlation Matrix", "Pearson r computed on 499,856 stratified valid trips.")
                cm = stats_json["correlation_matrix"]
                feats = cm["features"]
                vals = cm["values"]
                c_pts = []
                for i in range(len(feats)):
                    for j in range(len(feats)):
                        c_pts.append([j, i, round(float(vals[i][j]), 2)])

                opt_corr = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "position": "top"},
                    "grid": {"left": 128, "right": 18, "top": 14, "bottom": 96},
                    "xAxis": {
                        "type": "category",
                        "data": feats,
                        "axisLabel": {"rotate": 35, "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": feats,
                        "inverse": True,
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["ink"]},
                    },
                    "visualMap": {
                        "min": -1,
                        "max": 1,
                        "show": False,
                        "inRange": {"color": ["#1D4ED8", "#93C5FD", "#F8F7F4", "#F5B951", "#9A3412"]},
                    },
                    "series": [
                        {
                            "type": "heatmap",
                            "data": c_pts,
                            "label": {
                                "show": True,
                                "fontFamily": "IBM Plex Mono, monospace",
                                "fontSize": 10,
                                "color": INK["ink"],
                            },
                            "itemStyle": {"borderColor": "#FFFFFF", "borderWidth": 1},
                        }
                    ],
                }
                st_echarts(options=opt_corr, height="430px", key="ec_corr")

            with s2:
                render_chart_head("Inferential Hypothesis Tests", "Non-parametric and parametric tests run with SciPy (α = 0.05).")
                t1 = stats_json["hypothesis_tests"]["tip_rate_peak_vs_offpeak"]
                t2 = stats_json["hypothesis_tests"]["fare_per_mile_by_borough"]

                st.markdown(
                    f'<div class="stat-callout">'
                    f'<div class="stat-callout-title">1. Credit Card Tip Rate: Peak vs. Off-Peak (Reject H₀)</div>'
                    f'<div class="stat-callout-nums">'
                    f'Peak median: <b>{t1["peak_median"]*100:.2f}%</b> · Off-Peak: <b>{t1["offpeak_median"]*100:.2f}%</b> · '
                    f'Welch t = <b>{t1["welch_t"]:.2f}</b> · Cohen\'s d = <b>{t1["cohens_d"]:.3f}</b> · p &lt; <b>1e-300</b>'
                    f'</div>'
                    f'<p class="stat-callout-body">Across {t1["peak_n"] + t1["offpeak_n"]:,} credit-card trips, weekday rush-hour riders tip 1.39 percentage points more than off-peak riders.</p>'
                    f'</div>'
                    f'<div class="stat-callout" style="border-left-color: #1D4ED8;">'
                    f'<div class="stat-callout-title">2. Metered Fare per Mile Across Boroughs (Reject H₀)</div>'
                    f'<div class="stat-callout-nums">'
                    f'Kruskal-Wallis H = <b>{t2["kruskal_wallis_h"]:,.1f}</b> · ANOVA F = <b>{t2["anova_f"]:,.1f}</b> · '
                    f'ε² = <b>{t2["epsilon_squared"]:.3f}</b> · p &lt; <b>1e-300</b>'
                    f'</div>'
                    f'<p class="stat-callout-body">Manhattan trips average $7.58/mi median compared to $4.14/mi in Queens, where airport highway rides cover more distance per dollar.</p>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                st.dataframe(pd.DataFrame(t2["borough_summary"]), width="stretch", hide_index=True)

            with st.expander("Full descriptive statistics table (NumPy / SciPy)"):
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

            render_stat_strip(
                [
                    {"label": "Raw Records", "value": fmt_compact(raw_n), "sub": f"{raw_n:,} ingested across 6 files"},
                    {"label": "Rejected Records", "value": fmt_compact(rejected_n), "sub": f"{rejected_n:,} failed validity or dedup"},
                    {"label": "Valid Trips Retained", "value": fmt_compact(valid_n), "sub": f"{valid_n:,} written to Silver"},
                    {"label": "Retention Rate", "value": f"{ret_pct:.2f}%", "sub": "After physics rules & dedup"},
                ]
            )

            c_left, c_right = st.columns(2, gap="large")

            with c_left:
                render_chart_head("Preprocessing Funnel", "Remaining records after each sequential cleaning rule.")
                f_stages = adf["stage"].tolist()[::-1]
                f_vals = [round(int(v) / 1e6, 2) for v in adf["records_remaining"].tolist()[::-1]]
                opt_fun = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": 18, "right": 56, "top": 14, "bottom": 34, "containLabel": True},
                    "xAxis": {
                        "type": "value",
                        "name": "Millions",
                        "min": 19.0,
                        "max": 20.6,
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": f_stages,
                        "axisTick": {"show": False},
                        "axisLabel": {"fontSize": 11, "color": INK["ink"]},
                    },
                    "series": [
                        {
                            "name": "Records (M)",
                            "type": "bar",
                            "barMaxWidth": 22,
                            "data": [
                                {
                                    "value": v,
                                    "itemStyle": {
                                        "color": INK["sage"] if i == 0 else (INK["cobalt"] if i == len(f_vals) - 1 else "#94A3B8"),
                                        "borderRadius": [0, 3, 3, 0],
                                    },
                                }
                                for i, v in enumerate(f_vals)
                            ],
                            "label": {
                                "show": True,
                                "position": "right",
                                "formatter": "{c}M",
                                "fontFamily": "IBM Plex Mono, monospace",
                                "fontSize": 10,
                                "color": INK["ink"],
                            },
                        }
                    ],
                }
                st_echarts(options=opt_fun, height="380px", key="ec_funnel")

            with c_right:
                render_chart_head("Rejected Records by Rule", "Exact count removed at each cleaning step.")
                drops = adf[adf["records_dropped"] > 0].sort_values("records_dropped", ascending=True)
                opt_drop = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": 18, "right": 66, "top": 14, "bottom": 34, "containLabel": True},
                    "xAxis": {
                        "type": "value",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "yAxis": {
                        "type": "category",
                        "data": drops["stage"].tolist(),
                        "axisTick": {"show": False},
                        "axisLabel": {"fontSize": 11, "color": INK["ink"]},
                    },
                    "series": [
                        {
                            "name": "Rejected",
                            "type": "bar",
                            "barMaxWidth": 22,
                            "data": [int(v) for v in drops["records_dropped"]],
                            "itemStyle": {"color": INK["brick"], "borderRadius": [0, 3, 3, 0]},
                            "label": {
                                "show": True,
                                "position": "right",
                                "fontFamily": "IBM Plex Mono, monospace",
                                "fontSize": 10,
                                "color": INK["ink"],
                            },
                        }
                    ],
                }
                st_echarts(options=opt_drop, height="380px", key="ec_drops")

        if miss_json:
            st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
            render_chart_head("Pre-Imputation Missingness Audit", "Five vendor-reported columns were null on the exact same 1,975,985 rows (9.72%).")
            mdf = pd.DataFrame(miss_json).sort_values("null_pct", ascending=False)
            mc1, mc2 = st.columns([1.15, 1.0], gap="large")
            with mc1:
                nz = mdf[mdf["null_count"] > 0]
                opt_m = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": 50, "right": 18, "top": 24, "bottom": 58},
                    "xAxis": {
                        "type": "category",
                        "data": nz["column_name"].tolist(),
                        "axisLabel": {"rotate": 18, "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["ink"]},
                    },
                    "yAxis": {
                        "type": "value",
                        "max": 12,
                        "name": "Null %",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "series": [
                        {
                            "name": "Null %",
                            "type": "bar",
                            "barMaxWidth": 38,
                            "data": [round(float(v), 2) for v in nz["null_pct"]],
                            "itemStyle": {"color": INK["ochre"], "borderRadius": [3, 3, 0, 0]},
                            "label": {
                                "show": True,
                                "position": "top",
                                "formatter": "{c}%",
                                "fontFamily": "IBM Plex Mono, monospace",
                                "fontSize": 11,
                                "color": INK["ink"],
                            },
                        }
                    ],
                }
                st_echarts(options=opt_m, height="330px", key="ec_miss")
            with mc2:
                st.dataframe(mdf, width="stretch", hide_index=True, height=330)

    # -------------------------------------------------------------------------
    # TAB 4: PANDAS VS. SPARK
    # -------------------------------------------------------------------------
    with tab4:
        bench_df = load_parquet("benchmarks")
        if bench_df is None or bench_df.empty:
            st.info("Benchmark results (data/gold/benchmarks.parquet) not found.")
        else:
            bench_df = bench_df.copy()
            bench_df["rows_m"] = (bench_df["rows"] / 1e6).astype(int)
            bench_df["workload_short"] = bench_df["workload"].map(WORKLOAD_SHORT).fillna(bench_df["workload"])

            b20 = bench_df[bench_df["rows"] == 20_000_000]
            w20_p = float(b20[(b20["workload"] == "window_ranking") & (b20["engine"].str.contains("Pandas"))]["median_sec"].iloc[0])
            w20_s = float(b20[(b20["workload"] == "window_ranking") & (b20["engine"].str.contains("Spark"))]["median_sec"].iloc[0])
            etl20_pmem = float(b20[(b20["workload"] == "etl_cleaning") & (b20["engine"].str.contains("Pandas"))]["peak_mem_mb"].iloc[0])
            etl20_smem = float(b20[(b20["workload"] == "etl_cleaning") & (b20["engine"].str.contains("Spark"))]["peak_mem_mb"].iloc[0])

            render_stat_strip(
                [
                    {"label": "20M Window Speedup", "value": f"{w20_p / w20_s:.2f}×", "sub": f"Spark {w20_s:.2f}s vs Pandas {w20_p:.2f}s"},
                    {"label": "Crossover Scale", "value": "1M – 5M", "sub": "Spark reaches 1.73× at 5M rows"},
                    {"label": "Pandas Peak RSS (20M)", "value": f"{etl20_pmem / 1024:.2f} GB", "sub": "73% of 15.3 GB host RAM"},
                    {"label": "Spark Driver+Store (20M)", "value": f"{etl20_smem:.0f} MB", "sub": "Bounded inside 2×3 GiB workers"},
                ]
            )

            w_choice = st.segmented_control(
                "Workload",
                options=["window_ranking", "join_aggregation", "etl_cleaning"],
                default="window_ranking",
                format_func=lambda x: WORKLOAD_SHORT[x],
                label_visibility="collapsed",
            ) or "window_ranking"

            sub = bench_df[bench_df["workload"] == w_choice].sort_values("rows_m")
            sizes = [f"{m}M" for m in sorted(sub["rows_m"].unique())]
            p_sub = sub[sub["engine"].str.contains("Pandas")].sort_values("rows_m")
            s_sub = sub[sub["engine"].str.contains("Spark")].sort_values("rows_m")

            render_chart_head(
                f"Execution Time Scaling: {WORKLOAD_SHORT[w_choice]}",
                "Median wall-clock seconds across 3 runs per dataset size.",
            )
            opt_scale = {
                **base_echarts_option(),
                "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis"},
                "legend": {"top": 6, "right": 16, "textStyle": {"color": INK["ink"], "fontSize": 12}},
                "grid": {"left": 60, "right": 26, "top": 42, "bottom": 40},
                "xAxis": {
                    "type": "category",
                    "data": sizes,
                    "name": "Dataset Size",
                    "nameLocation": "middle",
                    "nameGap": 26,
                    "axisLine": {"lineStyle": {"color": INK["rule"]}},
                    "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 11, "color": INK["ink"]},
                },
                "yAxis": {
                    "type": "value",
                    "name": "Seconds",
                    "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                    "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 11, "color": INK["muted"]},
                },
                "series": [
                    {
                        "name": "Pandas (Single-Process)",
                        "type": "line",
                        "data": [round(float(v), 2) for v in p_sub["median_sec"]],
                        "symbolSize": 9,
                        "lineStyle": {"width": 2.8, "color": INK["ochre"]},
                        "itemStyle": {"color": INK["ochre"]},
                        "label": {"show": True, "position": "top", "formatter": "{c}s", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
                    },
                    {
                        "name": "PySpark (Docker 1M+2W)",
                        "type": "line",
                        "data": [round(float(v), 2) for v in s_sub["median_sec"]],
                        "symbolSize": 9,
                        "lineStyle": {"width": 2.8, "color": INK["cobalt"]},
                        "itemStyle": {"color": INK["cobalt"]},
                        "label": {"show": True, "position": "bottom", "formatter": "{c}s", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 11},
                    },
                ],
            }
            st_echarts(options=opt_scale, height="360px", key=f"ec_scale_{w_choice}")

            st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
            piv_med = bench_df.pivot_table(
                index=["rows_m", "workload_short"], columns="engine", values="median_sec"
            ).reset_index()
            p_col = next((c for c in piv_med.columns if "Pandas" in str(c)), None)
            s_col = next((c for c in piv_med.columns if "Spark" in str(c)), None)

            p1, p2 = st.columns(2, gap="large")
            with p1:
                render_chart_head("Spark Speedup Factor", "Pandas time divided by Spark time; above 1.0× means Spark is faster.")
                if p_col and s_col:
                    piv_med["speedup"] = (piv_med[p_col] / piv_med[s_col]).round(2)
                    sp_series = []
                    w_colors = {
                        "Window & Ranking": INK["cobalt"],
                        "Join & Aggregation": INK["ochre"],
                        "ETL & Cleaning": "#94A3B8",
                    }
                    for w_lbl in ["Window & Ranking", "Join & Aggregation", "ETL & Cleaning"]:
                        ws = piv_med[piv_med["workload_short"] == w_lbl].sort_values("rows_m")
                        s_item = {
                            "name": w_lbl,
                            "type": "bar",
                            "barMaxWidth": 24,
                            "data": ws["speedup"].tolist(),
                            "itemStyle": {"color": w_colors[w_lbl], "borderRadius": [3, 3, 0, 0]},
                            "label": {"show": True, "position": "top", "formatter": "{c}×", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10},
                        }
                        if w_lbl == "Window & Ranking":
                            s_item["markLine"] = {
                                "silent": True,
                                "symbol": "none",
                                "lineStyle": {"type": "dashed", "color": INK["ink"], "width": 1.2},
                                "label": {"formatter": "1.0× parity", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10},
                                "data": [{"yAxis": 1.0}],
                            }
                        sp_series.append(s_item)

                    opt_sp = {
                        **base_echarts_option(),
                        "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                        "legend": {"top": 4, "right": 10, "textStyle": {"fontSize": 11, "color": INK["muted"]}},
                        "grid": {"left": 48, "right": 18, "top": 52, "bottom": 34},
                        "xAxis": {
                            "type": "category",
                            "data": sizes,
                            "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 11, "color": INK["ink"]},
                        },
                        "yAxis": {
                            "type": "value",
                            "name": "Speedup (×)",
                            "max": 4.4,
                            "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                            "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                        },
                        "series": sp_series,
                    }
                    st_echarts(options=opt_sp, height="350px", key="ec_speedup")

            with p2:
                render_chart_head("Peak Memory Usage", "Pandas process RSS grows linearly toward OOM; Spark stays bounded.")
                mem_agg = bench_df.groupby(["rows_m", "engine"], as_index=False)["peak_mem_mb"].max()
                pm = mem_agg[mem_agg["engine"].str.contains("Pandas")].sort_values("rows_m")
                sm = mem_agg[mem_agg["engine"].str.contains("Spark")].sort_values("rows_m")

                opt_mem = {
                    **base_echarts_option(),
                    "tooltip": {**base_echarts_option()["tooltip"], "trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "legend": {"top": 4, "right": 10, "textStyle": {"fontSize": 11, "color": INK["muted"]}},
                    "grid": {"left": 62, "right": 18, "top": 52, "bottom": 34},
                    "xAxis": {
                        "type": "category",
                        "data": sizes,
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 11, "color": INK["ink"]},
                    },
                    "yAxis": {
                        "type": "value",
                        "name": "MB",
                        "splitLine": {"lineStyle": {"color": INK["rule"], "type": "dashed"}},
                        "axisLabel": {"fontFamily": "IBM Plex Mono, monospace", "fontSize": 10, "color": INK["muted"]},
                    },
                    "series": [
                        {
                            "name": "Pandas RSS (MB)",
                            "type": "bar",
                            "barMaxWidth": 28,
                            "data": [round(float(v)) for v in pm["peak_mem_mb"]],
                            "itemStyle": {"color": INK["brick"], "borderRadius": [3, 3, 0, 0]},
                            "label": {"show": True, "position": "top", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10},
                        },
                        {
                            "name": "Spark Driver+Store (MB)",
                            "type": "bar",
                            "barMaxWidth": 28,
                            "data": [round(float(v)) for v in sm["peak_mem_mb"]],
                            "itemStyle": {"color": INK["cobalt"], "borderRadius": [3, 3, 0, 0]},
                            "label": {"show": True, "position": "top", "fontFamily": "IBM Plex Mono, monospace", "fontSize": 10},
                        },
                    ],
                }
                st_echarts(options=opt_mem, height="350px", key="ec_mem")

            with st.expander("Raw benchmark run table (24 configurations × 3 runs)"):
                st.dataframe(
                    bench_df[
                        ["engine", "workload_short", "rows", "median_sec", "min_sec", "max_sec", "peak_mem_mb", "output_rows"]
                    ],
                    width="stretch",
                    hide_index=True,
                )


if __name__ == "__main__":
    main()
