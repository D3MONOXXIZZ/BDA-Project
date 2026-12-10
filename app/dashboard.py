"""NYC Taxi Big Data Analytics — 4-Tab Interactive Streamlit Dashboard (Guideline #4 & #6).

Reads exclusively from data/gold/ (ADR-0002) for sub-second interactive performance.
Run with:
    streamlit run app/dashboard.py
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

from src.config import GOLD_DIR

MONTH_NAMES = {1: "Jan 2024", 2: "Feb 2024", 3: "Mar 2024", 4: "Apr 2024", 5: "May 2024", 6: "Jun 2024"}
DOW_ORDER = [2, 3, 4, 5, 6, 7, 1]
DOW_LABELS = {2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat", 1: "Sun"}
WORKLOAD_LABELS = {
    "etl_cleaning": "Workload 1: ETL & Cleaning",
    "join_aggregation": "Workload 2: Dimension Join + Aggregation",
    "window_ranking": "Workload 3: Window & Ranking Analytics",
}

st.set_page_config(
    page_title="NYC Taxi Big Data Analytics",
    page_icon="🚕",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def load_parquet(name: str) -> pd.DataFrame | None:
    p = GOLD_DIR / f"{name}.parquet"
    if not p.exists():
        return None
    return pd.read_parquet(p)


@st.cache_data(show_spinner=False)
def load_json(name: str):
    p = GOLD_DIR / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_geojson() -> dict | None:
    p = GOLD_DIR / "nyc_taxi_zones.geojson"
    if not p.exists():
        return None
    gj = json.loads(p.read_text(encoding="utf-8"))
    # Normalize feature id to integer LocationID for Plotly choropleth join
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


def main() -> None:
    st.title("🚕 NYC Yellow Taxi Big Data Analytics (Jan–Jun 2024)")
    st.caption(
        "Medallion Lakehouse Pipeline (Apache Spark Docker Cluster + Python/NumPy/Pandas/SciPy) "
        "| Serving pre-aggregated Gold tables"
    )

    kpi_df = load_parquet("kpi_summary")
    if kpi_df is None:
        st.warning(
            "Gold tables have not been generated yet. Run the download script and PySpark "
            "preprocessing/aggregation jobs first (see README.md)."
        )
        st.stop()

    # Global Sidebar Filters
    st.sidebar.header("Global Filters")
    avail_months = sorted(kpi_df["pickup_month"].dropna().unique().astype(int).tolist())
    sel_months = st.sidebar.multiselect(
        "Study Months",
        options=avail_months,
        default=avail_months,
        format_func=lambda m: MONTH_NAMES.get(m, str(m)),
    )
    avail_boroughs = sorted([b for b in kpi_df["pickup_borough"].dropna().unique().tolist() if b != "Unknown"])
    sel_boroughs = st.sidebar.multiselect(
        "Pickup Boroughs",
        options=avail_boroughs,
        default=avail_boroughs,
    )
    window_opt = st.sidebar.radio(
        "Time Window",
        options=["All Windows", "Peak Window", "Off-Peak Window"],
        index=0,
        help="Peak Window = Mon–Fri 07:00–09:59 & 16:00–19:59 (see GLOSSARY.md).",
    )
    st.sidebar.divider()
    st.sidebar.info(
        "**Domain Notes**\n"
        "- **Valid Trip**: Passed all temporal, physical, and financial rules.\n"
        "- **Credit Card Tip Rate**: Computed strictly on credit-card trips.\n"
        "- **Metered Fare** vs. **Gross Charge**: Base meter vs. total passenger charge."
    )

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Overview & Geospatial",
            "2. Fare, Tip & Statistics",
            "3. Data Quality & Preprocessing",
            "4. Performance Evaluation (Pandas vs. Spark)",
        ]
    )

    # -------------------------------------------------------------------------
    # TAB 1: OVERVIEW & GEOSPATIAL
    # -------------------------------------------------------------------------
    with tab1:
        fkpi = filter_frame(kpi_df, sel_months, sel_boroughs, window_opt)
        total_trips = int(fkpi["valid_trips"].sum())
        total_gross = float(fkpi["gross_charge_sum"].sum())
        avg_fare = float(fkpi["metered_fare_sum"].sum() / total_trips) if total_trips else 0.0
        cc_trips = float(fkpi["cc_trips"].sum())
        avg_cc_tip = float(fkpi["cc_tip_rate_sum"].sum() / cc_trips * 100.0) if cc_trips else 0.0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Valid Trips", f"{total_trips:,}")
        c2.metric("Total Gross Charge", f"${total_gross / 1e6:,.2f}M")
        c3.metric("Avg Metered Fare", f"${avg_fare:,.2f}")
        c4.metric("Credit Card Tip Rate", f"{avg_cc_tip:.2f}%")

        st.divider()
        col_map, col_heat = st.columns([1.15, 1.0])

        with col_map:
            st.subheader("NYC Taxi Zone Choropleth Map")
            zone_df = load_parquet("zone_summary")
            geojson = load_geojson()
            map_metric = st.selectbox(
                "Map Metric",
                options=["valid_trips", "gross_charge_sum"],
                format_func=lambda x: "Valid Trips" if x == "valid_trips" else "Total Gross Charge ($)",
            )
            if zone_df is not None and geojson is not None:
                fz = filter_frame(zone_df, sel_months, sel_boroughs, window_opt)
                z_agg = (
                    fz.groupby(["PULocationID", "pickup_borough", "pickup_zone"], as_index=False)
                    .agg(valid_trips=("valid_trips", "sum"), gross_charge_sum=("gross_charge_sum", "sum"))
                )
                fig_map = px.choropleth_mapbox(
                    z_agg,
                    geojson=geojson,
                    locations="PULocationID",
                    color=map_metric,
                    hover_name="pickup_zone",
                    hover_data={"pickup_borough": True, "valid_trips": ":,", "gross_charge_sum": ":$,.0f"},
                    color_continuous_scale="YlOrRd",
                    mapbox_style="carto-positron",
                    zoom=9.6,
                    center={"lat": 40.7306, "lon": -73.9352},
                    opacity=0.72,
                    height=460,
                )
                fig_map.update_layout(margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig_map, use_container_width=True)
            else:
                st.info("Zone GeoJSON or zone_summary.parquet not found.")

        with col_heat:
            st.subheader("Temporal Demand Heatmap (Day × Hour)")
            heat_df = load_parquet("temporal_heatmap")
            if heat_df is not None:
                fh = filter_frame(heat_df, sel_months, sel_boroughs, window_opt)
                piv = fh.groupby(["pickup_dow", "pickup_hour"])["valid_trips"].sum().unstack(fill_value=0)
                piv = piv.reindex(DOW_ORDER).fillna(0)
                piv.index = [DOW_LABELS[d] for d in piv.index]
                fig_h = px.imshow(
                    piv,
                    labels=dict(x="Hour of Day", y="Day of Week", color="Valid Trips"),
                    color_continuous_scale="YlOrRd",
                    aspect="auto",
                    height=460,
                )
                fig_h.update_layout(margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig_h, use_container_width=True)

        daily_df = load_parquet("daily_trends")
        if daily_df is not None:
            st.subheader("Daily Valid Trips Trend")
            fd = filter_frame(daily_df, sel_months, sel_boroughs, window_opt)
            d_agg = fd.groupby("pickup_date", as_index=False).agg(
                valid_trips=("valid_trips", "sum"), gross_charge_sum=("gross_charge_sum", "sum")
            )
            fig_d = px.line(
                d_agg.sort_values("pickup_date"),
                x="pickup_date",
                y="valid_trips",
                labels={"pickup_date": "Date", "valid_trips": "Valid Trips"},
                height=300,
            )
            fig_d.update_layout(margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig_d, use_container_width=True)

    # -------------------------------------------------------------------------
    # TAB 2: FARE, TIP & STATISTICAL ANALYTICS
    # -------------------------------------------------------------------------
    with tab2:
        col_b, col_z = st.columns(2)
        with col_b:
            st.subheader("Gross Charge by Pickup Borough")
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
                text_auto=".3s",
                labels={"gross_charge_sum": "Gross Charge ($)", "pickup_borough": "Borough"},
                height=380,
            )
            st.plotly_chart(fig_b, use_container_width=True)

        with col_z:
            st.subheader("Top 12 Pickup Taxi Zones by Gross Charge")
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
                    orientation="h",
                    labels={"gross_charge_sum": "Gross Charge ($)", "pickup_zone": "Taxi Zone"},
                    height=380,
                )
                st.plotly_chart(fig_tz, use_container_width=True)

        st.divider()
        sample_df = load_parquet("stratified_sample")
        if sample_df is not None:
            fs = filter_frame(sample_df, sel_months, sel_boroughs, window_opt)
            fs["Window"] = np.where(fs["is_peak_window"], "Peak Window", "Off-Peak Window")
            d1, d2 = st.columns(2)
            with d1:
                st.subheader("Metered Fare Distribution (<= $80)")
                fig_f = px.histogram(
                    fs[fs["fare_amount"] <= 80],
                    x="fare_amount",
                    color="Window",
                    nbins=40,
                    barmode="overlay",
                    histnorm="probability density",
                    opacity=0.6,
                    labels={"fare_amount": "Metered Fare ($)"},
                    height=340,
                )
                st.plotly_chart(fig_f, use_container_width=True)
            with d2:
                st.subheader("Credit Card Tip Rate: Peak vs. Off-Peak")
                cc = fs.dropna(subset=["credit_card_tip_rate"])
                cc = cc[(cc["credit_card_tip_rate"] >= 0) & (cc["credit_card_tip_rate"] <= 0.5)].copy()
                cc["tip_pct"] = cc["credit_card_tip_rate"] * 100.0
                fig_tip = px.box(
                    cc,
                    x="Window",
                    y="tip_pct",
                    color="Window",
                    labels={"tip_pct": "Credit Card Tip Rate (%)"},
                    height=340,
                )
                st.plotly_chart(fig_tip, use_container_width=True)

        st.divider()
        stats_json = load_json("statistical_analysis.json")
        if stats_json:
            s_col1, s_col2 = st.columns([1.05, 1.0])
            with s_col1:
                st.subheader("Feature Correlation Matrix (Pearson)")
                cm = stats_json["correlation_matrix"]
                corr_df = pd.DataFrame(cm["values"], index=cm["features"], columns=cm["features"])
                fig_c = px.imshow(
                    corr_df,
                    text_auto=".2f",
                    color_continuous_scale="RdBu_r",
                    zmin=-1,
                    zmax=1,
                    height=430,
                )
                st.plotly_chart(fig_c, use_container_width=True)

            with s_col2:
                st.subheader("Inferential Hypothesis Tests (NumPy / SciPy)")
                t1 = stats_json["hypothesis_tests"]["tip_rate_peak_vs_offpeak"]
                t2 = stats_json["hypothesis_tests"]["fare_per_mile_by_borough"]

                st.markdown(f"**Test 1 — {t1['name']}**")
                st.write(
                    f"- Peak median: **{t1['peak_median']*100:.2f}%** (n={t1['peak_n']:,}) vs. "
                    f"Off-Peak median: **{t1['offpeak_median']*100:.2f}%** (n={t1['offpeak_n']:,})\n"
                    f"- Mann-Whitney U = `{t1['mann_whitney_u']:,.1f}`, p = `{t1['mann_whitney_p']:.3e}` | "
                    f"Welch t = `{t1['welch_t']:.2f}`, Cohen's d = `{t1['cohens_d']:.4f}`\n"
                    f"- Decision (α = 0.05): **{'Reject H₀' if t1['reject_null_at_0_05'] else 'Fail to Reject H₀'}**"
                )

                st.markdown(f"**Test 2 — {t2['name']}**")
                st.write(
                    f"- Kruskal-Wallis H = `{t2['kruskal_wallis_h']:,.2f}`, p = `{t2['kruskal_wallis_p']:.3e}` | "
                    f"ANOVA F = `{t2['anova_f']:,.2f}`, ε² = `{t2['epsilon_squared']:.5f}`\n"
                    f"- Decision (α = 0.05): **{'Reject H₀' if t2['reject_null_at_0_05'] else 'Fail to Reject H₀'}**"
                )
                st.dataframe(pd.DataFrame(t2["borough_summary"]), use_container_width=True, hide_index=True)

            with st.expander("Full Descriptive Statistics Table (Stratified Sample)"):
                st.dataframe(pd.DataFrame(stats_json["descriptive_stats"]), use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # TAB 3: DATA QUALITY & PREPROCESSING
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

            q1, q2, q3, q4 = st.columns(4)
            q1.metric("Raw Records Ingested", f"{raw_n:,}")
            q2.metric("Rejected Records", f"{rejected_n:,}")
            q3.metric("Valid Trips Retained", f"{valid_n:,}")
            q4.metric("Retention Rate", f"{ret_pct:.2f}%")

            c_left, c_right = st.columns(2)
            with c_left:
                st.subheader("Data Quality Audit Funnel")
                fig_fun = go.Figure(
                    go.Funnel(
                        y=adf["stage"],
                        x=adf["records_remaining"],
                        textinfo="value+percent initial",
                    )
                )
                fig_fun.update_layout(height=420, margin=dict(l=0, r=0, t=20, b=0))
                st.plotly_chart(fig_fun, use_container_width=True)

            with c_right:
                st.subheader("Rejected Records by Validity Rule")
                drops = adf[adf["records_dropped"] > 0].sort_values("records_dropped", ascending=True)
                fig_dr = px.bar(
                    drops,
                    x="records_dropped",
                    y="stage",
                    orientation="h",
                    text_auto=",",
                    color_discrete_sequence=["#d9534f"],
                    labels={"records_dropped": "Rejected Records", "stage": "Rule"},
                    height=420,
                )
                st.plotly_chart(fig_dr, use_container_width=True)

        if miss_json:
            st.divider()
            st.subheader("Pre-Imputation Missingness Audit")
            mdf = pd.DataFrame(miss_json).sort_values("null_pct", ascending=False)
            mc1, mc2 = st.columns([1.2, 1.0])
            with mc1:
                fig_m = px.bar(
                    mdf[mdf["null_count"] > 0],
                    x="column_name",
                    y="null_pct",
                    text_auto=".2f",
                    labels={"column_name": "Column", "null_pct": "Null Rate (%)"},
                    height=340,
                )
                st.plotly_chart(fig_m, use_container_width=True)
            with mc2:
                st.dataframe(mdf, use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # TAB 4: PERFORMANCE EVALUATION (PANDAS VS. SPARK)
    # -------------------------------------------------------------------------
    with tab4:
        bench_df = load_parquet("benchmarks")
        if bench_df is None or bench_df.empty:
            st.info("Benchmark results (`data/gold/benchmarks.parquet`) not yet generated.")
        else:
            bench_df = bench_df.copy()
            bench_df["rows_m"] = bench_df["rows"] / 1e6
            bench_df["workload_label"] = bench_df["workload"].map(WORKLOAD_LABELS).fillna(bench_df["workload"])

            w_choice = st.selectbox(
                "Select Workload",
                options=["all"] + sorted(bench_df["workload"].unique().tolist()),
                format_func=lambda x: "All Workloads (Faceted)" if x == "all" else WORKLOAD_LABELS.get(x, x),
            )
            bdf = bench_df if w_choice == "all" else bench_df[bench_df["workload"] == w_choice]

            st.subheader("Execution Time Scaling Curve (1M → 20M Rows)")
            fig_scale = px.line(
                bdf.sort_values("rows_m"),
                x="rows_m",
                y="median_sec",
                color="engine",
                facet_col="workload_label" if w_choice == "all" else None,
                markers=True,
                labels={
                    "rows_m": "Dataset Size (Million Rows)",
                    "median_sec": "Median Execution Time (s)",
                    "engine": "Engine",
                },
                height=420,
            )
            st.plotly_chart(fig_scale, use_container_width=True)

            # Speedup Factor & Peak Memory
            piv_med = bench_df.pivot_table(index=["rows_m", "workload_label"], columns="engine", values="median_sec").reset_index()
            pandas_col = next((c for c in piv_med.columns if "Pandas" in str(c)), None)
            spark_col = next((c for c in piv_med.columns if "Spark" in str(c)), None)

            p1, p2 = st.columns(2)
            with p1:
                st.subheader("Speedup Factor (Pandas Time / Spark Time)")
                if pandas_col and spark_col:
                    piv_med["speedup_x"] = piv_med[pandas_col] / piv_med[spark_col]
                    fig_sp = px.bar(
                        piv_med,
                        x="rows_m",
                        y="speedup_x",
                        color="workload_label",
                        barmode="group",
                        text_auto=".2f",
                        labels={"rows_m": "Dataset Size (Million Rows)", "speedup_x": "Spark Speedup (×)"},
                        height=370,
                    )
                    fig_sp.add_hline(y=1.0, line_dash="dash", line_color="gray", annotation_text="1.0× Parity")
                    st.plotly_chart(fig_sp, use_container_width=True)
                else:
                    st.info("Run both Pandas and Spark benchmarks to view speedup factor.")

            with p2:
                st.subheader("Peak Memory Usage (MB)")
                fig_mem = px.bar(
                    bdf,
                    x="rows_m",
                    y="peak_mem_mb",
                    color="engine",
                    barmode="group",
                    labels={"rows_m": "Dataset Size (Million Rows)", "peak_mem_mb": "Peak Memory (MB)"},
                    height=370,
                )
                st.plotly_chart(fig_mem, use_container_width=True)

            with st.expander("Raw Benchmark Run Results"):
                st.dataframe(
                    bench_df[["engine", "workload_label", "rows", "median_sec", "min_sec", "max_sec", "peak_mem_mb", "output_rows"]],
                    use_container_width=True,
                    hide_index=True,
                )


if __name__ == "__main__":
    main()
