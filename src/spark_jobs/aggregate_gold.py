"""PySpark Silver -> Gold analytical aggregation job.

Produces compact Gold Parquet tables for sub-second Streamlit dashboard serving
plus a stratified 500k-row sample for NumPy/Pandas/SciPy inferential statistics.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import GOLD_DIR, GOLD_SAMPLE_ROWS, PROCESSED_DIR


def create_spark(app_name: str = "NYC-Taxi-Gold-Agg") -> SparkSession:
    return (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.parquet.enableVectorizedReader", "true")
        .config("spark.sql.shuffle.partitions", "24")
        .config("spark.sql.adaptive.enabled", "true")
        .getOrCreate()
    )


def write_gold(df, name: str) -> None:
    out = str(GOLD_DIR / f"{name}.parquet")
    df.coalesce(1).write.mode("overwrite").parquet(out)
    print(f"[gold] Wrote {name}.parquet")


def run_gold_aggregation() -> None:
    t0 = time.perf_counter()
    spark = create_spark()
    spark.sparkContext.setLogLevel("WARN")

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    silver = spark.read.parquet(str(PROCESSED_DIR / "yellow_trips_silver"))

    # 1. KPI Summary (sliced by Month, Borough, Peak Window for dynamic sidebar filtering)
    kpi_summary = silver.groupBy("pickup_month", "pickup_borough", "is_peak_window").agg(
        F.count(F.lit(1)).alias("valid_trips"),
        F.sum("total_amount").alias("gross_charge_sum"),
        F.sum("fare_amount").alias("metered_fare_sum"),
        F.sum("tip_amount").alias("tip_amount_sum"),
        F.sum("trip_distance").alias("trip_distance_sum"),
        F.sum("duration_min").alias("duration_min_sum"),
        F.sum(F.when(F.col("credit_card_tip_rate").isNotNull(), 1).otherwise(0)).alias("cc_trips"),
        F.sum(F.coalesce(F.col("credit_card_tip_rate"), F.lit(0.0))).alias("cc_tip_rate_sum"),
    )
    write_gold(kpi_summary, "kpi_summary")

    # 2. Temporal Demand Heatmap (Month x Borough x Day-of-Week x Hour)
    temporal_heatmap = silver.groupBy(
        "pickup_month", "pickup_borough", "pickup_dow", "pickup_hour", "is_peak_window"
    ).agg(
        F.count(F.lit(1)).alias("valid_trips"),
        F.sum("total_amount").alias("gross_charge_sum"),
        F.avg("fare_amount").alias("avg_metered_fare"),
        F.avg("avg_speed_mph").alias("avg_speed_mph"),
    )
    write_gold(temporal_heatmap, "temporal_heatmap")

    # 3. Taxi Zone Summary (for Choropleth Map & Top Zones)
    zone_summary = silver.groupBy(
        "pickup_month", "is_peak_window", "PULocationID", "pickup_borough", "pickup_zone"
    ).agg(
        F.count(F.lit(1)).alias("valid_trips"),
        F.sum("total_amount").alias("gross_charge_sum"),
        F.sum("fare_amount").alias("metered_fare_sum"),
        F.avg("trip_distance").alias("avg_distance_mi"),
        F.sum(F.when(F.col("credit_card_tip_rate").isNotNull(), 1).otherwise(0)).alias("cc_trips"),
        F.sum(F.coalesce(F.col("credit_card_tip_rate"), F.lit(0.0))).alias("cc_tip_rate_sum"),
    )
    write_gold(zone_summary, "zone_summary")

    # 4. Borough OD Flows & Top Routes
    borough_od = silver.groupBy(
        "pickup_month", "is_peak_window", "pickup_borough", "dropoff_borough"
    ).agg(
        F.count(F.lit(1)).alias("valid_trips"),
        F.sum("total_amount").alias("gross_charge_sum"),
        F.avg("fare_amount").alias("avg_metered_fare"),
        F.avg("trip_distance").alias("avg_distance_mi"),
    )
    write_gold(borough_od, "borough_od")

    top_routes = (
        silver.groupBy("pickup_borough", "pickup_zone", "dropoff_borough", "dropoff_zone")
        .agg(
            F.count(F.lit(1)).alias("valid_trips"),
            F.sum("total_amount").alias("gross_charge_sum"),
            F.avg("fare_amount").alias("avg_metered_fare"),
            F.avg("trip_distance").alias("avg_distance_mi"),
            F.avg("duration_min").alias("avg_duration_min"),
        )
        .orderBy(F.desc("valid_trips"))
        .limit(100)
    )
    write_gold(top_routes, "top_routes")

    # 5. Daily Trends
    daily_trends = silver.groupBy(
        "pickup_date", "pickup_month", "pickup_borough", "is_peak_window"
    ).agg(
        F.count(F.lit(1)).alias("valid_trips"),
        F.sum("total_amount").alias("gross_charge_sum"),
        F.avg("fare_amount").alias("avg_metered_fare"),
    )
    write_gold(daily_trends, "daily_trends")

    # 6. Stratified 500k Sample across pickup_month for NumPy/Pandas/SciPy stats & distributions
    month_counts = {
        int(r["pickup_month"]): int(r["cnt"])
        for r in silver.groupBy("pickup_month").agg(F.count(F.lit(1)).alias("cnt")).collect()
    }
    total_valid = sum(month_counts.values())
    target_frac = min(1.0, GOLD_SAMPLE_ROWS / max(total_valid, 1))
    fractions = {m: target_frac for m in month_counts}

    sample_cols = [
        "pickup_month",
        "pickup_dow",
        "pickup_hour",
        "is_peak_window",
        "pickup_borough",
        "pickup_zone",
        "dropoff_borough",
        "payment_type",
        "passenger_count",
        "trip_distance",
        "duration_min",
        "avg_speed_mph",
        "fare_amount",
        "tip_amount",
        "tolls_amount",
        "congestion_surcharge",
        "Airport_fee",
        "total_amount",
        "fare_per_mile",
        "credit_card_tip_rate",
    ]
    strat_sample = silver.select(*sample_cols).sampleBy("pickup_month", fractions=fractions, seed=42)
    write_gold(strat_sample, "stratified_sample")

    elapsed = time.perf_counter() - t0
    print(f"[done] All Gold tables generated in {elapsed:.1f}s")
    spark.stop()


if __name__ == "__main__":
    run_gold_aggregation()
