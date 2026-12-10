"""Conventional Python/Pandas benchmark runner (Guideline #5).

Prepares exact-sized Parquet input slices [1M, 5M, 10M, 20M] rows (shared with
benchmark_spark.py for apples-to-apples I/O) and runs the same 3 workloads x 3 runs:
  1. etl_cleaning          - Read, validity filter, impute, deduplicate, write Parquet
  2. join_aggregation      - Double zone join + grouped revenue & percentile metrics
  3. window_ranking        - 3-hour rolling borough demand + top-5 zone ranking per borough

Tracks wall-clock time (median/min/max) and peak RSS memory via psutil.
Writes data/gold/benchmark_pandas.json and merges with Spark results into
data/gold/benchmarks.parquet when both exist.
"""

from __future__ import annotations

import gc
import json
import shutil
import statistics
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import pyarrow as pa
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    BENCHMARK_ROW_SIZES,
    BENCHMARK_RUNS,
    DEDUP_COLUMNS,
    GOLD_DIR,
    MAX_AVG_SPEED_MPH,
    MAX_DURATION_MIN,
    MAX_FARE_AMOUNT,
    MAX_TRIP_DISTANCE_MI,
    MIN_DURATION_MIN,
    MIN_FARE_AMOUNT,
    MIN_TOTAL_AMOUNT,
    MIN_TRIP_DISTANCE_MI,
    PAYMENT_TYPE_CREDIT_CARD,
    PROCESSED_DIR,
    RAW_DIR,
    STUDY_END,
    STUDY_MONTHS,
    STUDY_START,
    STUDY_YEAR,
)


CANONICAL_COLS = [
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "RatecodeID",
    "store_and_fwd_flag",
    "PULocationID",
    "DOLocationID",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
    "Airport_fee",
]


def prepare_benchmark_inputs() -> Path:
    """Create exact 1M, 5M, 10M, 20M row Parquet slices with harmonized schema."""
    bench_dir = PROCESSED_DIR / "benchmark_inputs"
    bench_dir.mkdir(parents=True, exist_ok=True)

    needed = [n for n in BENCHMARK_ROW_SIZES if not (bench_dir / f"rows_{n // 1_000_000}M.parquet").exists()]
    if not needed:
        print("[prep] All benchmark input Parquet files already exist.")
        return bench_dir

    print("[prep] Building harmonized benchmark input slices from data/raw/ ...")
    frames: list[pd.DataFrame] = []
    max_needed = max(BENCHMARK_ROW_SIZES)
    accumulated = 0
    for m in STUDY_MONTHS:
        p = RAW_DIR / f"yellow_tripdata_{STUDY_YEAR}-{m:02d}.parquet"
        df = pd.read_parquet(p)
        for c in list(df.columns):
            if c.lower() == "airport_fee" and c != "Airport_fee":
                df = df.rename(columns={c: "Airport_fee"})
        if "Airport_fee" not in df.columns:
            df["Airport_fee"] = 0.0
        df = df[CANONICAL_COLS].copy()
        df["VendorID"] = df["VendorID"].astype("Int32")
        df["PULocationID"] = df["PULocationID"].astype("Int32")
        df["DOLocationID"] = df["DOLocationID"].astype("Int32")
        df["payment_type"] = df["payment_type"].astype("Int64")
        for fcol in [
            "passenger_count",
            "trip_distance",
            "RatecodeID",
            "fare_amount",
            "extra",
            "mta_tax",
            "tip_amount",
            "tolls_amount",
            "improvement_surcharge",
            "total_amount",
            "congestion_surcharge",
            "Airport_fee",
        ]:
            df[fcol] = df[fcol].astype("float64")
        df["store_and_fwd_flag"] = df["store_and_fwd_flag"].astype("string")
        frames.append(df)
        accumulated += len(df)
        if accumulated >= max_needed:
            break

    full_df = pd.concat(frames, ignore_index=True)
    del frames
    gc.collect()

    actual_total = len(full_df)
    print(f"[prep] Loaded {actual_total:,} raw rows for slicing.")
    for n in BENCHMARK_ROW_SIZES:
        out_path = bench_dir / f"rows_{n // 1_000_000}M.parquet"
        if out_path.exists():
            continue
        take = min(n, actual_total)
        slice_df = full_df.iloc[:take]
        # Write with 1M-row groups so Spark distributes cleanly across workers
        table = pa.Table.from_pandas(slice_df, preserve_index=False)
        pq.write_table(table, out_path, row_group_size=500_000)
        print(f"[prep] Wrote {out_path.name} ({take:,} rows, {out_path.stat().st_size / 1e6:.1f} MB)")

    del full_df
    gc.collect()
    return bench_dir


def measure_with_peak_ram(fn) -> tuple[float, float, int]:
    """Run fn() and return (elapsed_sec, peak_rss_mb, output_rows)."""
    proc = psutil.Process()
    peak_rss = proc.memory_info().rss
    stop_event = threading.Event()

    def monitor():
        nonlocal peak_rss
        while not stop_event.is_set():
            rss = proc.memory_info().rss
            if rss > peak_rss:
                peak_rss = rss
            time.sleep(0.05)

    t = threading.Thread(target=monitor, daemon=True)
    t.start()
    t0 = time.perf_counter()
    try:
        out = fn()
    finally:
        elapsed = time.perf_counter() - t0
        stop_event.set()
        t.join(timeout=1.0)
    return elapsed, round(peak_rss / (1024 * 1024), 1), int(out)


def workload_etl_cleaning(input_path: Path, tmp_out: Path) -> int:
    if tmp_out.exists():
        tmp_out.unlink()
    df = pd.read_parquet(input_path)
    df["duration_min"] = (
        df["tpep_dropoff_datetime"] - df["tpep_pickup_datetime"]
    ).dt.total_seconds() / 60.0
    df["avg_speed_mph"] = np.where(
        df["duration_min"] > 0, df["trip_distance"] / (df["duration_min"] / 60.0), np.nan
    )
    mask = (
        (df["tpep_pickup_datetime"] >= pd.Timestamp(STUDY_START))
        & (df["tpep_pickup_datetime"] < pd.Timestamp(STUDY_END))
        & (df["tpep_dropoff_datetime"] > df["tpep_pickup_datetime"])
        & (df["fare_amount"] >= MIN_FARE_AMOUNT)
        & (df["fare_amount"] <= MAX_FARE_AMOUNT)
        & (df["total_amount"] >= MIN_TOTAL_AMOUNT)
        & (df["trip_distance"] >= MIN_TRIP_DISTANCE_MI)
        & (df["trip_distance"] <= MAX_TRIP_DISTANCE_MI)
        & (df["duration_min"] >= MIN_DURATION_MIN)
        & (df["duration_min"] <= MAX_DURATION_MIN)
        & (df["avg_speed_mph"] <= MAX_AVG_SPEED_MPH)
    )
    df = df.loc[mask].copy()
    df["passenger_count"] = df["passenger_count"].fillna(1.0)
    df["RatecodeID"] = df["RatecodeID"].fillna(1.0)
    df["store_and_fwd_flag"] = df["store_and_fwd_flag"].fillna("N")
    df["congestion_surcharge"] = df["congestion_surcharge"].fillna(0.0)
    df["Airport_fee"] = df["Airport_fee"].fillna(0.0)
    df = df.drop_duplicates(subset=DEDUP_COLUMNS, keep="first")
    df.to_parquet(tmp_out, index=False)
    nrows = len(df)
    del df
    gc.collect()
    return nrows


def workload_join_aggregation(input_path: Path, zones_df: pd.DataFrame) -> int:
    cols = [
        "tpep_pickup_datetime",
        "PULocationID",
        "DOLocationID",
        "payment_type",
        "fare_amount",
        "tip_amount",
        "total_amount",
    ]
    df = pd.read_parquet(input_path, columns=cols)
    pu = zones_df[["LocationID", "Borough", "Zone"]].rename(
        columns={"LocationID": "PULocationID", "Borough": "pickup_borough", "Zone": "pickup_zone"}
    )
    do = zones_df[["LocationID", "Borough"]].rename(
        columns={"LocationID": "DOLocationID", "Borough": "dropoff_borough"}
    )
    df = df.merge(pu, on="PULocationID", how="left").merge(do, on="DOLocationID", how="left")
    df["pickup_borough"] = df["pickup_borough"].fillna("Unknown")
    df["pickup_zone"] = df["pickup_zone"].fillna("Unknown")
    df["pickup_hour"] = df["tpep_pickup_datetime"].dt.hour
    df["cc_tip_rate"] = np.where(
        (df["payment_type"] == PAYMENT_TYPE_CREDIT_CARD) & (df["fare_amount"] > 0),
        df["tip_amount"] / df["fare_amount"],
        np.nan,
    )
    agg = df.groupby(["pickup_borough", "pickup_zone", "pickup_hour"], observed=True).agg(
        trips=("total_amount", "size"),
        gross_charge_sum=("total_amount", "sum"),
        avg_fare=("fare_amount", "mean"),
        p50_fare=("fare_amount", "median"),
        p95_fare=("fare_amount", lambda s: np.quantile(s.to_numpy(), 0.95)),
        avg_cc_tip_rate=("cc_tip_rate", "mean"),
    )
    nrows = len(agg)
    del df, agg
    gc.collect()
    return nrows


def workload_window_ranking(input_path: Path, zones_df: pd.DataFrame) -> int:
    cols = ["tpep_pickup_datetime", "PULocationID", "total_amount"]
    df = pd.read_parquet(input_path, columns=cols)
    pu = zones_df[["LocationID", "Borough", "Zone"]].rename(
        columns={"LocationID": "PULocationID", "Borough": "pickup_borough", "Zone": "pickup_zone"}
    )
    df = df.merge(pu, on="PULocationID", how="left")
    df["pickup_borough"] = df["pickup_borough"].fillna("Unknown")
    df["pickup_zone"] = df["pickup_zone"].fillna("Unknown")
    df["pickup_date"] = df["tpep_pickup_datetime"].dt.floor("D")
    df["pickup_hour"] = df["tpep_pickup_datetime"].dt.hour

    # Part A: 3-hour rolling demand per borough
    hourly = (
        df.groupby(["pickup_borough", "pickup_date", "pickup_hour"], observed=True)
        .agg(trips=("total_amount", "size"), gross_charge=("total_amount", "sum"))
        .reset_index()
        .sort_values(["pickup_borough", "pickup_date", "pickup_hour"])
    )
    hourly["rolling_3h_trips"] = (
        hourly.groupby("pickup_borough")["trips"]
        .transform(lambda s: s.rolling(3, min_periods=1).mean())
    )

    # Part B: Top 5 pickup zones per borough
    zone_rev = (
        df.groupby(["pickup_borough", "pickup_zone"], observed=True)
        .agg(trips=("total_amount", "size"), gross_charge=("total_amount", "sum"))
        .reset_index()
    )
    zone_rev["rnk"] = zone_rev.groupby("pickup_borough")["gross_charge"].rank(
        method="dense", ascending=False
    )
    top5 = zone_rev[zone_rev["rnk"] <= 5]

    out = len(hourly) + len(top5)
    del df, hourly, zone_rev, top5
    gc.collect()
    return out


def merge_benchmarks() -> None:
    """Combine Pandas and Spark benchmark JSONs into data/gold/benchmarks.parquet."""
    records = []
    for name in ("benchmark_pandas.json", "benchmark_spark.json"):
        p = GOLD_DIR / name
        if p.exists():
            records.extend(json.loads(p.read_text(encoding="utf-8")))
    if records:
        df = pd.DataFrame(records)
        df.to_parquet(GOLD_DIR / "benchmarks.parquet", index=False)
        print(f"[merge] Wrote {len(df)} benchmark rows to data/gold/benchmarks.parquet")


def run_benchmarks() -> None:
    bench_dir = prepare_benchmark_inputs()
    tmp_out = PROCESSED_DIR / "_tmp_pandas_bench.parquet"
    zones_df = pd.read_csv(RAW_DIR / "taxi_zone_lookup.csv")

    results = []
    workloads = [
        ("etl_cleaning", lambda p: workload_etl_cleaning(p, tmp_out)),
        ("join_aggregation", lambda p: workload_join_aggregation(p, zones_df)),
        ("window_ranking", lambda p: workload_window_ranking(p, zones_df)),
    ]

    for nrows in BENCHMARK_ROW_SIZES:
        in_path = bench_dir / f"rows_{nrows // 1_000_000}M.parquet"
        for wname, fn in workloads:
            times = []
            mems = []
            last_out = 0
            for run_idx in range(1, BENCHMARK_RUNS + 1):
                gc.collect()
                elapsed, peak_mb, last_out = measure_with_peak_ram(lambda: fn(in_path))
                times.append(elapsed)
                mems.append(peak_mb)
                print(
                    f"[pandas] {nrows // 1_000_000}M | {wname:16s} | "
                    f"run {run_idx}/{BENCHMARK_RUNS}: {elapsed:.2f}s (out={last_out:,}, peak_rss={peak_mb:.0f} MB)"
                )
            results.append(
                {
                    "engine": "Pandas (Single-Process)",
                    "rows": nrows,
                    "workload": wname,
                    "runs_sec": [round(t, 4) for t in times],
                    "median_sec": round(statistics.median(times), 4),
                    "min_sec": round(min(times), 4),
                    "max_sec": round(max(times), 4),
                    "peak_mem_mb": round(max(mems), 1),
                    "output_rows": int(last_out),
                }
            )

    if tmp_out.exists():
        tmp_out.unlink()

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    out_file = GOLD_DIR / "benchmark_pandas.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"[done] Pandas benchmark results saved to {out_file}")
    merge_benchmarks()


if __name__ == "__main__":
    run_benchmarks()
