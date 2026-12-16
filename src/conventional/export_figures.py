"""Export static publication-quality figures to docs/figures/ (Guideline #4 & #7).

Reads exclusively from data/gold/ and writes 6 PNG figures:
  01_data_quality_audit.png
  02_temporal_demand_heatmap.png
  03_borough_zone_revenue.png
  04_fare_tip_distributions.png
  05_correlation_matrix.png
  06_performance_evaluation.png
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import FIGURES_DIR, GOLD_DIR

sns.set_theme(style="whitegrid", context="notebook", font_scale=1.05)
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]


def save_fig(fig: plt.Figure, filename: str) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIGURES_DIR / filename
    fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[fig] Saved {out.name}")


def plot_data_quality_audit() -> None:
    audit = json.loads((GOLD_DIR / "data_quality_audit.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(audit)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2), gridspec_kw={"width_ratios": [1.3, 1.0]})

    # Left: Remaining records progression
    colors = ["#2b5c8f"] + ["#c0392b"] * (len(df) - 2) + ["#27ae60"]
    bars = ax1.barh(df["stage"][::-1], df["records_remaining"][::-1] / 1e6, color=colors[::-1])
    ax1.set_xlabel("Records Remaining (Millions)")
    ax1.set_title("Preprocessing Funnel: Raw Records to Valid Trips", fontweight="bold")
    for bar in bars:
        w = bar.get_width()
        ax1.text(w + 0.15, bar.get_y() + bar.get_height() / 2, f"{w:.2f}M", va="center", fontsize=9)
    ax1.set_xlim(0, df["records_remaining"].max() / 1e6 * 1.18)

    # Right: Rejected records breakdown per rule
    drops = df[df["records_dropped"] > 0].sort_values("records_dropped", ascending=True)
    bars2 = ax2.barh(drops["stage"], drops["records_dropped"] / 1e3, color="#d9534f")
    ax2.set_xlabel("Rejected Records (Thousands)")
    ax2.set_title("Rejected Records by Validity Rule", fontweight="bold")
    for bar in bars2:
        w = bar.get_width()
        ax2.text(w + max(drops["records_dropped"] / 1e3) * 0.02, bar.get_y() + bar.get_height() / 2, f"{w:,.1f}k", va="center", fontsize=9)
    ax2.set_xlim(0, (drops["records_dropped"].max() / 1e3) * 1.22)

    fig.tight_layout()
    save_fig(fig, "01_data_quality_audit.png")


def plot_temporal_demand_heatmap() -> None:
    df = pd.read_parquet(GOLD_DIR / "temporal_heatmap.parquet")
    piv = df.groupby(["pickup_dow", "pickup_hour"])["valid_trips"].sum().unstack(fill_value=0)
    # Spark dayofweek: 1=Sun, 2=Mon .. 7=Sat -> reorder Mon..Sun
    dow_order = [2, 3, 4, 5, 6, 7, 1]
    dow_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    piv = piv.reindex(dow_order)
    piv.index = dow_labels

    fig, ax = plt.subplots(figsize=(13, 4.8))
    sns.heatmap(
        piv / 1e3,
        cmap="YlOrRd",
        linewidths=0.3,
        cbar_kws={"label": "Valid Trips (Thousands)"},
        ax=ax,
    )
    ax.set_title("NYC Yellow Taxi Temporal Demand Heatmap (Jan–Jun 2024)", fontweight="bold", pad=12)
    ax.set_xlabel("Hour of Day (0–23)")
    ax.set_ylabel("Day of Week")
    save_fig(fig, "02_temporal_demand_heatmap.png")


def plot_borough_zone_revenue() -> None:
    kpi = pd.read_parquet(GOLD_DIR / "kpi_summary.parquet")
    zones = pd.read_parquet(GOLD_DIR / "zone_summary.parquet")

    b_rev = (
        kpi.groupby("pickup_borough", as_index=False)["gross_charge_sum"]
        .sum()
        .sort_values("gross_charge_sum", ascending=True)
    )
    b_rev = b_rev[b_rev["pickup_borough"] != "Unknown"]

    top_z = (
        zones.groupby(["pickup_zone", "pickup_borough"], as_index=False)["gross_charge_sum"]
        .sum()
        .sort_values("gross_charge_sum", ascending=False)
        .head(10)
        .iloc[::-1]
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.4))

    bars1 = ax1.barh(b_rev["pickup_borough"], b_rev["gross_charge_sum"] / 1e6, color="#1f77b4")
    ax1.set_xlabel("Total Gross Charge ($ Millions)")
    ax1.set_title("Gross Charge by Pickup Borough", fontweight="bold")
    for b in bars1:
        w = b.get_width()
        ax1.text(w + b_rev["gross_charge_sum"].max() / 1e6 * 0.015, b.get_y() + b.get_height() / 2, f"${w:,.1f}M", va="center", fontsize=9)
    ax1.set_xlim(0, b_rev["gross_charge_sum"].max() / 1e6 * 1.2)

    bars2 = ax2.barh(top_z["pickup_zone"], top_z["gross_charge_sum"] / 1e6, color="#ff7f0e")
    ax2.set_xlabel("Total Gross Charge ($ Millions)")
    ax2.set_title("Top 10 Pickup Taxi Zones by Gross Charge", fontweight="bold")
    for b in bars2:
        w = b.get_width()
        ax2.text(w + top_z["gross_charge_sum"].max() / 1e6 * 0.015, b.get_y() + b.get_height() / 2, f"${w:,.1f}M", va="center", fontsize=9)
    ax2.set_xlim(0, top_z["gross_charge_sum"].max() / 1e6 * 1.22)

    fig.tight_layout()
    save_fig(fig, "03_borough_zone_revenue.png")


def plot_fare_tip_distributions() -> None:
    df = pd.read_parquet(GOLD_DIR / "stratified_sample.parquet")
    df["Window"] = np.where(df["is_peak_window"], "Peak Window", "Off-Peak Window")

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))

    # 1. Metered Fare (clipped at $80 for visual clarity)
    sub_f = df[df["fare_amount"] <= 80]
    sns.histplot(data=sub_f, x="fare_amount", hue="Window", bins=40, stat="density", common_norm=False, alpha=0.45, ax=axes[0])
    axes[0].set_title("Metered Fare Distribution (<= $80)", fontweight="bold")
    axes[0].set_xlabel("Metered Fare ($)")

    # 2. Trip Distance (clipped at 20 mi)
    sub_d = df[df["trip_distance"] <= 20]
    sns.histplot(data=sub_d, x="trip_distance", hue="Window", bins=40, stat="density", common_norm=False, alpha=0.45, ax=axes[1])
    axes[1].set_title("Trip Distance Distribution (<= 20 mi)", fontweight="bold")
    axes[1].set_xlabel("Trip Distance (miles)")

    # 3. Credit Card Tip Rate (0% - 50%)
    cc = df.dropna(subset=["credit_card_tip_rate"])
    cc = cc[(cc["credit_card_tip_rate"] >= 0.0) & (cc["credit_card_tip_rate"] <= 0.5)]
    sns.boxplot(data=cc, x="Window", y=cc["credit_card_tip_rate"] * 100.0, palette=["#1f77b4", "#ff7f0e"], ax=axes[2])
    axes[2].set_title("Credit Card Tip Rate: Peak vs. Off-Peak", fontweight="bold")
    axes[2].set_ylabel("Credit Card Tip Rate (% of Metered Fare)")
    axes[2].set_xlabel("")

    fig.tight_layout()
    save_fig(fig, "04_fare_tip_distributions.png")


def plot_correlation_matrix() -> None:
    stats_data = json.loads((GOLD_DIR / "statistical_analysis.json").read_text(encoding="utf-8"))
    cm = stats_data["correlation_matrix"]
    corr_df = pd.DataFrame(cm["values"], index=cm["features"], columns=cm["features"])

    fig, ax = plt.subplots(figsize=(8.5, 6.8))
    sns.heatmap(
        corr_df,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        vmin=-1,
        vmax=1,
        square=True,
        linewidths=0.5,
        ax=ax,
    )
    ax.set_title("Pearson Correlation Matrix of Trip Features", fontweight="bold", pad=12)
    save_fig(fig, "05_correlation_matrix.png")


def plot_performance_evaluation() -> None:
    bench_path = GOLD_DIR / "benchmarks.parquet"
    if not bench_path.exists():
        print("[skip] benchmarks.parquet not yet present; skipping 06_performance_evaluation.png")
        return

    df = pd.read_parquet(bench_path)
    df["rows_m"] = df["rows"] / 1e6

    workloads = ["etl_cleaning", "join_aggregation", "window_ranking"]
    titles = {
        "etl_cleaning": "Workload 1: ETL & Cleaning",
        "join_aggregation": "Workload 2: Dimension Join + Aggregation",
        "window_ranking": "Workload 3: Window & Ranking Analytics",
    }

    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8))
    for ax, w in zip(axes, workloads):
        sub = df[df["workload"] == w].sort_values("rows_m")
        for engine, grp in sub.groupby("engine"):
            ax.plot(grp["rows_m"], grp["median_sec"], marker="o", linewidth=2.2, label=engine)
            ax.fill_between(grp["rows_m"], grp["min_sec"], grp["max_sec"], alpha=0.15)
        ax.set_title(titles[w], fontweight="bold")
        ax.set_xlabel("Dataset Size (Million Rows)")
        ax.set_ylabel("Median Execution Time (seconds)")
        ax.legend(frameon=True, fontsize=8.5)
        ax.grid(True, linestyle="--", alpha=0.5)

    fig.suptitle("Conventional (Pandas) vs. Distributed (PySpark) Scaling Performance", fontweight="bold", y=1.03)
    fig.tight_layout()
    save_fig(fig, "06_performance_evaluation.png")


def plot_traffic_vs_demand() -> None:
    stats_data = json.loads((GOLD_DIR / "statistical_analysis.json").read_text(encoding="utf-8"))
    hourly = pd.DataFrame(stats_data["story_insights"]["manhattan_hourly_speed_demand"])

    fig, ax1 = plt.subplots(figsize=(11.5, 4.8))
    ax1.axvspan(13, 18, color="#f59e0b", alpha=0.14, label="Afternoon Gridlock (1–6 PM)")
    bars = ax1.bar(
        hourly["hour"],
        hourly["valid_trips"] / 1e6,
        color="#d97706",
        alpha=0.55,
        width=0.72,
        label="Valid Trips (Millions)",
    )
    ax1.set_xlabel("Hour of Day (0–23)")
    ax1.set_ylabel("Manhattan Valid Trips (Millions)", color="#9a3412", fontweight="bold")
    ax1.tick_params(axis="y", labelcolor="#9a3412")
    ax1.set_xticks(range(0, 24))

    ax2 = ax1.twinx()
    ax2.plot(
        hourly["hour"],
        hourly["avg_speed_mph"],
        color="#1d4ed8",
        marker="o",
        linewidth=2.6,
        markersize=5.5,
        label="Average Speed (mph)",
    )
    ax2.set_ylabel("Average Speed (mph)", color="#1d4ed8", fontweight="bold")
    ax2.tick_params(axis="y", labelcolor="#1d4ed8")
    ax2.set_ylim(5, 21)
    ax2.grid(False)

    min_row = hourly.loc[hourly["avg_speed_mph"].idxmin()]
    ax2.annotate(
        f"Slowest: {min_row['avg_speed_mph']:.1f} mph ({int(min_row['hour'])}:00)",
        xy=(min_row["hour"], min_row["avg_speed_mph"]),
        xytext=(min_row["hour"] - 4.8, min_row["avg_speed_mph"] - 2.3),
        arrowprops=dict(arrowstyle="->", color="#1d4ed8", lw=1.3),
        fontsize=9.5,
        fontweight="bold",
        color="#1d4ed8",
    )

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True, fontsize=9)
    ax1.set_title(
        "The Rush-Hour Trap: Manhattan Cab Speeds Drop by Half Right as Demand Peaks",
        fontweight="bold",
        pad=12,
    )
    fig.tight_layout()
    save_fig(fig, "07_traffic_vs_demand.png")


def main() -> None:
    plot_data_quality_audit()
    plot_temporal_demand_heatmap()
    plot_borough_zone_revenue()
    plot_fare_tip_distributions()
    plot_correlation_matrix()
    plot_performance_evaluation()
    plot_traffic_vs_demand()
    print("[done] All static report figures exported to docs/figures/.")


if __name__ == "__main__":
    main()
