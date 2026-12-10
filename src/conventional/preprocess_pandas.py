"""Conventional single-process Python/Pandas preprocessing module (Guideline #1).

Provides an exact Pandas equivalent of the Bronze -> Silver domain cleaning,
missing-value imputation, composite-key deduplication, and feature enrichment
pipeline, runnable on the committed sample or any raw Parquet slice.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    DEDUP_COLUMNS,
    MAX_AVG_SPEED_MPH,
    MAX_DURATION_MIN,
    MAX_FARE_AMOUNT,
    MAX_TRIP_DISTANCE_MI,
    MIN_DURATION_MIN,
    MIN_FARE_AMOUNT,
    MIN_TOTAL_AMOUNT,
    MIN_TRIP_DISTANCE_MI,
    PANDAS_WEEKDAYS,
    PAYMENT_TYPE_CREDIT_CARD,
    PEAK_HOURS,
    SAMPLE_DIR,
    STUDY_END,
    STUDY_START,
    STUDY_YEAR,
)


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    for c in list(df.columns):
        if c.lower() == "airport_fee" and c != "Airport_fee":
            df = df.rename(columns={c: "Airport_fee"})
    if "Airport_fee" not in df.columns:
        df["Airport_fee"] = 0.0
    return df


def preprocess_dataframe(
    raw_df: pd.DataFrame, zones_df: pd.DataFrame | None = None
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Clean, impute, deduplicate, and enrich a raw Yellow Taxi DataFrame."""
    df = normalize_columns(raw_df.copy())
    audit: dict[str, int] = {"raw_records": len(df)}

    df["tpep_pickup_datetime"] = pd.to_datetime(df["tpep_pickup_datetime"], errors="coerce")
    df["tpep_dropoff_datetime"] = pd.to_datetime(df["tpep_dropoff_datetime"], errors="coerce")
    df["duration_min"] = (
        df["tpep_dropoff_datetime"] - df["tpep_pickup_datetime"]
    ).dt.total_seconds() / 60.0
    df["avg_speed_mph"] = np.where(
        df["duration_min"] > 0, df["trip_distance"] / (df["duration_min"] / 60.0), np.nan
    )

    study_start = pd.Timestamp(STUDY_START)
    study_end = pd.Timestamp(STUDY_END)

    rules = [
        (
            "out_of_window_timestamps",
            (df["tpep_pickup_datetime"] >= study_start)
            & (df["tpep_pickup_datetime"] < study_end)
            & (df["tpep_dropoff_datetime"] > df["tpep_pickup_datetime"]),
        ),
        (
            "invalid_fare_or_gross_charge",
            (df["fare_amount"] >= MIN_FARE_AMOUNT)
            & (df["fare_amount"] <= MAX_FARE_AMOUNT)
            & (df["total_amount"] >= MIN_TOTAL_AMOUNT),
        ),
        (
            "invalid_trip_distance",
            (df["trip_distance"] >= MIN_TRIP_DISTANCE_MI)
            & (df["trip_distance"] <= MAX_TRIP_DISTANCE_MI),
        ),
        (
            "invalid_trip_duration",
            (df["duration_min"] >= MIN_DURATION_MIN)
            & (df["duration_min"] <= MAX_DURATION_MIN),
        ),
        (
            "impossible_avg_speed",
            df["avg_speed_mph"] <= MAX_AVG_SPEED_MPH,
        ),
    ]

    mask = pd.Series(True, index=df.index)
    for name, cond in rules:
        cond_filled = cond.fillna(False)
        dropped = int((mask & ~cond_filled).sum())
        audit[f"dropped_{name}"] = dropped
        mask &= cond_filled

    df = df.loc[mask].copy()

    # Missing-value imputation
    fill_values = {
        "passenger_count": 1.0,
        "RatecodeID": 1.0,
        "store_and_fwd_flag": "N",
        "congestion_surcharge": 0.0,
        "Airport_fee": 0.0,
        "extra": 0.0,
        "mta_tax": 0.0,
        "tip_amount": 0.0,
        "tolls_amount": 0.0,
        "improvement_surcharge": 0.0,
    }
    for col, val in fill_values.items():
        if col in df.columns:
            df[col] = df[col].fillna(val)
    df["passenger_count"] = np.where(df["passenger_count"] <= 0, 1, df["passenger_count"]).astype(int)

    # Composite-key deduplication
    before_dedup = len(df)
    df = df.drop_duplicates(subset=DEDUP_COLUMNS, keep="first")
    audit["dropped_duplicates"] = before_dedup - len(df)
    audit["valid_trips"] = len(df)

    # Derived canonical columns
    df["pickup_month"] = df["tpep_pickup_datetime"].dt.month
    df["pickup_date"] = df["tpep_pickup_datetime"].dt.date
    df["pickup_hour"] = df["tpep_pickup_datetime"].dt.hour
    df["pickup_dow_pandas"] = df["tpep_pickup_datetime"].dt.day_of_week
    df["is_peak_window"] = df["pickup_dow_pandas"].isin(PANDAS_WEEKDAYS) & df["pickup_hour"].isin(
        PEAK_HOURS
    )
    df["fare_per_mile"] = df["fare_amount"] / df["trip_distance"]
    df["credit_card_tip_rate"] = np.where(
        df["payment_type"] == PAYMENT_TYPE_CREDIT_CARD,
        df["tip_amount"] / df["fare_amount"],
        np.nan,
    )

    if zones_df is not None:
        pu = zones_df[["LocationID", "Borough", "Zone"]].rename(
            columns={"LocationID": "PULocationID", "Borough": "pickup_borough", "Zone": "pickup_zone"}
        )
        do = zones_df[["LocationID", "Borough", "Zone"]].rename(
            columns={"LocationID": "DOLocationID", "Borough": "dropoff_borough", "Zone": "dropoff_zone"}
        )
        df = df.merge(pu, on="PULocationID", how="left").merge(do, on="DOLocationID", how="left")
        for c in ("pickup_borough", "pickup_zone", "dropoff_borough", "dropoff_zone"):
            df[c] = df[c].fillna("Unknown")

    return df, audit


def main() -> None:
    t0 = time.perf_counter()
    sample_path = SAMPLE_DIR / f"yellow_tripdata_{STUDY_YEAR}_sample.parquet"
    zones_path = SAMPLE_DIR / "taxi_zone_lookup.csv"
    raw = pd.read_parquet(sample_path)
    zones = pd.read_csv(zones_path)
    cleaned, audit = preprocess_dataframe(raw, zones)
    elapsed = time.perf_counter() - t0
    print(f"[pandas-sample] Cleaned {len(cleaned):,} / {len(raw):,} rows in {elapsed:.2f}s")
    print("Audit:", audit)


if __name__ == "__main__":
    main()
