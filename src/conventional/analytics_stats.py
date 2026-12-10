"""Exploratory and inferential statistical analysis using Python, NumPy, Pandas, and SciPy (Guideline #3).

Reads data/gold/stratified_sample.parquet (~500k Valid Trips) and computes:
  - Comprehensive descriptive statistics (mean, std, quantiles, skewness, kurtosis)
  - Pearson correlation matrix across core numeric features
  - Hypothesis Test 1: Mann-Whitney U + Welch's t-test on Credit Card Tip Rate (Peak vs. Off-Peak)
  - Hypothesis Test 2: Kruskal-Wallis H + One-Way ANOVA on Metered Fare per Mile across Boroughs

Writes structured JSON to data/gold/statistical_analysis.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import GOLD_DIR


NUMERIC_FEATURES = [
    "trip_distance",
    "duration_min",
    "avg_speed_mph",
    "fare_amount",
    "tip_amount",
    "total_amount",
    "fare_per_mile",
    "credit_card_tip_rate",
]

CORR_FEATURES = [
    "trip_distance",
    "duration_min",
    "avg_speed_mph",
    "fare_amount",
    "tip_amount",
    "total_amount",
    "congestion_surcharge",
    "Airport_fee",
]


def compute_descriptive_stats(df: pd.DataFrame) -> list[dict]:
    rows = []
    for col in NUMERIC_FEATURES:
        arr = df[col].dropna().to_numpy(dtype=np.float64)
        if col == "credit_card_tip_rate":
            # Clip extreme data-entry tip outliers (>100% of fare) for stable higher moments
            arr = arr[(arr >= 0.0) & (arr <= 1.0)]
        q25, med, q75, p95, p99 = np.percentile(arr, [25, 50, 75, 95, 99])
        rows.append(
            {
                "feature": col,
                "count": int(arr.size),
                "mean": round(float(np.mean(arr)), 4),
                "std": round(float(np.std(arr, ddof=1)), 4),
                "min": round(float(np.min(arr)), 4),
                "q25": round(float(q25), 4),
                "median": round(float(med), 4),
                "q75": round(float(q75), 4),
                "p95": round(float(p95), 4),
                "p99": round(float(p99), 4),
                "max": round(float(np.max(arr)), 4),
                "skewness": round(float(stats.skew(arr)), 4),
                "kurtosis": round(float(stats.kurtosis(arr)), 4),
            }
        )
    return rows


def test_tip_rate_peak_vs_offpeak(df: pd.DataFrame) -> dict:
    cc = df.dropna(subset=["credit_card_tip_rate"]).copy()
    cc = cc[(cc["credit_card_tip_rate"] >= 0.0) & (cc["credit_card_tip_rate"] <= 1.0)]

    peak = cc.loc[cc["is_peak_window"] == True, "credit_card_tip_rate"].to_numpy(dtype=np.float64)
    offpeak = cc.loc[cc["is_peak_window"] == False, "credit_card_tip_rate"].to_numpy(dtype=np.float64)

    u_stat, u_pval = stats.mannwhitneyu(peak, offpeak, alternative="two-sided")
    t_stat, t_pval = stats.ttest_ind(peak, offpeak, equal_var=False)

    n1, n2 = len(peak), len(offpeak)
    # Rank-biserial correlation effect size
    rank_biserial = 1.0 - (2.0 * u_stat) / (n1 * n2)
    pooled_std = np.sqrt(((n1 - 1) * np.var(peak, ddof=1) + (n2 - 1) * np.var(offpeak, ddof=1)) / (n1 + n2 - 2))
    cohens_d = (np.mean(peak) - np.mean(offpeak)) / pooled_std if pooled_std > 0 else 0.0

    return {
        "name": "Credit Card Tip Rate: Peak Window vs. Off-Peak Window",
        "null_hypothesis": "Credit Card Tip Rate distributions are identical across Peak and Off-Peak Windows.",
        "peak_n": int(n1),
        "offpeak_n": int(n2),
        "peak_mean": round(float(np.mean(peak)), 5),
        "offpeak_mean": round(float(np.mean(offpeak)), 5),
        "peak_median": round(float(np.median(peak)), 5),
        "offpeak_median": round(float(np.median(offpeak)), 5),
        "mann_whitney_u": round(float(u_stat), 2),
        "mann_whitney_p": float(u_pval),
        "welch_t": round(float(t_stat), 4),
        "welch_p": float(t_pval),
        "rank_biserial_r": round(float(rank_biserial), 5),
        "cohens_d": round(float(cohens_d), 5),
        "reject_null_at_0_05": bool(u_pval < 0.05),
    }


def test_fare_per_mile_by_borough(df: pd.DataFrame) -> dict:
    sub = df[df["pickup_borough"].isin(["Manhattan", "Queens", "Brooklyn", "Bronx", "Staten Island", "EWR"])].copy()
    sub = sub[(sub["fare_per_mile"] > 0) & (sub["fare_per_mile"] <= 100.0)]

    groups = []
    borough_stats = []
    for b, g in sub.groupby("pickup_borough"):
        vals = g["fare_per_mile"].to_numpy(dtype=np.float64)
        if len(vals) < 30:
            continue
        groups.append(vals)
        q25, med, q75 = np.percentile(vals, [25, 50, 75])
        borough_stats.append(
            {
                "borough": str(b),
                "n": int(len(vals)),
                "mean": round(float(np.mean(vals)), 3),
                "median": round(float(med), 3),
                "iqr": round(float(q75 - q25), 3),
            }
        )

    h_stat, h_pval = stats.kruskal(*groups)
    f_stat, f_pval = stats.f_oneway(*groups)
    total_n = sum(len(g) for g in groups)
    k = len(groups)
    epsilon_sq = (h_stat - k + 1) / (total_n - k) if total_n > k else 0.0

    return {
        "name": "Metered Fare per Mile across NYC Boroughs",
        "null_hypothesis": "Metered Fare per Mile distributions are identical across all NYC Boroughs.",
        "borough_summary": sorted(borough_stats, key=lambda x: x["median"], reverse=True),
        "kruskal_wallis_h": round(float(h_stat), 2),
        "kruskal_wallis_p": float(h_pval),
        "anova_f": round(float(f_stat), 2),
        "anova_p": float(f_pval),
        "epsilon_squared": round(float(epsilon_sq), 5),
        "reject_null_at_0_05": bool(h_pval < 0.05),
    }


def run_statistical_analysis() -> None:
    sample_path = GOLD_DIR / "stratified_sample.parquet"
    if not sample_path.exists():
        raise FileNotFoundError(f"Missing Gold stratified sample: {sample_path}")

    df = pd.read_parquet(sample_path)
    print(f"[stats] Loaded stratified sample: {len(df):,} Valid Trips")

    desc = compute_descriptive_stats(df)
    corr_df = df[CORR_FEATURES].corr(method="pearson").round(4)
    tip_test = test_tip_rate_peak_vs_offpeak(df)
    borough_test = test_fare_per_mile_by_borough(df)

    output = {
        "sample_rows": int(len(df)),
        "descriptive_stats": desc,
        "correlation_matrix": {
            "features": list(corr_df.columns),
            "values": corr_df.to_numpy().tolist(),
        },
        "hypothesis_tests": {
            "tip_rate_peak_vs_offpeak": tip_test,
            "fare_per_mile_by_borough": borough_test,
        },
    }

    out_path = GOLD_DIR / "statistical_analysis.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"[done] Statistical analysis written to {out_path}")
    print(
        f"  - Tip Rate Peak vs Off-Peak: peak median={tip_test['peak_median']:.4f}, "
        f"off-peak median={tip_test['offpeak_median']:.4f}, p={tip_test['mann_whitney_p']:.3e}"
    )
    print(
        f"  - Fare/Mile across Boroughs: Kruskal-Wallis H={borough_test['kruskal_wallis_h']:.2f}, "
        f"p={borough_test['kruskal_wallis_p']:.3e}"
    )


if __name__ == "__main__":
    run_statistical_analysis()
