"""PySpark Bronze -> Silver preprocessing job.

Reads raw NYC Yellow Taxi Jan-Jun 2024 Parquet files and taxi_zone_lookup.csv,
computes Missingness and Data Quality Audits, applies domain validity filters,
imputes missing values, deduplicates on composite trip key, enriches with
canonical derived features and Taxi Zone/Borough names, and writes Silver Parquet.

Designed to run inside the apache/spark:3.5.3-python3 Docker cluster with zero
external Python dependencies beyond PySpark and the Python standard library.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, functions as F
from pyspark.sql.types import DoubleType, IntegerType, LongType, StringType, TimestampType

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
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
    PEAK_HOURS,
    PROCESSED_DIR,
    RAW_DIR,
    SPARK_WEEKDAYS,
    STUDY_END,
    STUDY_MONTHS,
    STUDY_START,
    STUDY_YEAR,
)


def create_spark(app_name: str = "NYC-Taxi-Preprocess") -> SparkSession:
    return (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.parquet.enableVectorizedReader", "true")
        .config("spark.sql.shuffle.partitions", "24")
        .config("spark.sql.adaptive.enabled", "true")
        .getOrCreate()
    )


def load_raw_union(spark: SparkSession) -> DataFrame:
    """Read monthly Parquet files with harmonized types across all months."""
    dfs: list[DataFrame] = []
    for m in STUDY_MONTHS:
        path = RAW_DIR / f"yellow_tripdata_{STUDY_YEAR}-{m:02d}.parquet"
        if not path.exists():
            raise FileNotFoundError(f"Missing raw Parquet file: {path}")
        df = spark.read.parquet(str(path))
        # Normalize column names (Airport_fee vs airport_fee across TLC releases)
        rename_map = {c: "Airport_fee" for c in df.columns if c.lower() == "airport_fee" and c != "Airport_fee"}
        for old, new in rename_map.items():
            df = df.withColumnRenamed(old, new)
        if "Airport_fee" not in df.columns:
            df = df.withColumn("Airport_fee", F.lit(0.0))

        df = df.select(
            F.col("VendorID").cast(IntegerType()).alias("VendorID"),
            F.col("tpep_pickup_datetime").cast(TimestampType()).alias("tpep_pickup_datetime"),
            F.col("tpep_dropoff_datetime").cast(TimestampType()).alias("tpep_dropoff_datetime"),
            F.col("passenger_count").cast(DoubleType()).alias("passenger_count"),
            F.col("trip_distance").cast(DoubleType()).alias("trip_distance"),
            F.col("RatecodeID").cast(DoubleType()).alias("RatecodeID"),
            F.col("store_and_fwd_flag").cast(StringType()).alias("store_and_fwd_flag"),
            F.col("PULocationID").cast(IntegerType()).alias("PULocationID"),
            F.col("DOLocationID").cast(IntegerType()).alias("DOLocationID"),
            F.col("payment_type").cast(LongType()).alias("payment_type"),
            F.col("fare_amount").cast(DoubleType()).alias("fare_amount"),
            F.col("extra").cast(DoubleType()).alias("extra"),
            F.col("mta_tax").cast(DoubleType()).alias("mta_tax"),
            F.col("tip_amount").cast(DoubleType()).alias("tip_amount"),
            F.col("tolls_amount").cast(DoubleType()).alias("tolls_amount"),
            F.col("improvement_surcharge").cast(DoubleType()).alias("improvement_surcharge"),
            F.col("total_amount").cast(DoubleType()).alias("total_amount"),
            F.col("congestion_surcharge").cast(DoubleType()).alias("congestion_surcharge"),
            F.col("Airport_fee").cast(DoubleType()).alias("Airport_fee"),
        )
        dfs.append(df)

    result = dfs[0]
    for d in dfs[1:]:
        result = result.unionByName(d)
    return result


def run_preprocessing() -> None:
    t0 = time.perf_counter()
    spark = create_spark()
    spark.sparkContext.setLogLevel("WARN")

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    raw_df = load_raw_union(spark)

    # 1. Compute Missingness Audit before imputation (single pass)
    audit_cols = [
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
        "tip_amount",
        "total_amount",
        "congestion_surcharge",
        "Airport_fee",
    ]
    null_exprs = [F.count(F.lit(1)).alias("total_rows")] + [
        F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(f"null_{c}") for c in audit_cols
    ]
    null_row = raw_df.agg(*null_exprs).collect()[0].asDict()
    total_raw = int(null_row["total_rows"])

    missingness_records = []
    for c in audit_cols:
        nc = int(null_row[f"null_{c}"])
        missingness_records.append(
            {
                "column_name": c,
                "null_count": nc,
                "null_pct": round(100.0 * nc / total_raw, 4) if total_raw else 0.0,
            }
        )
    (GOLD_DIR / "missingness_audit.json").write_text(
        json.dumps(missingness_records, indent=2), encoding="utf-8"
    )
    print(f"[audit] Total raw records: {total_raw:,}")

    # 2. Sequential Domain Validity Audit + Filtering
    df = raw_df.withColumn(
        "duration_min",
        (F.unix_timestamp("tpep_dropoff_datetime") - F.unix_timestamp("tpep_pickup_datetime")) / 60.0,
    ).withColumn(
        "avg_speed_mph",
        F.when(F.col("duration_min") > 0, F.col("trip_distance") / (F.col("duration_min") / 60.0)),
    )

    rules = [
        (
            "Out-of-window timestamps",
            (F.col("tpep_pickup_datetime") >= F.lit(STUDY_START))
            & (F.col("tpep_pickup_datetime") < F.lit(STUDY_END))
            & (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime")),
        ),
        (
            "Invalid fare or gross charge",
            (F.col("fare_amount") >= F.lit(MIN_FARE_AMOUNT))
            & (F.col("fare_amount") <= F.lit(MAX_FARE_AMOUNT))
            & (F.col("total_amount") >= F.lit(MIN_TOTAL_AMOUNT)),
        ),
        (
            "Invalid trip distance",
            (F.col("trip_distance") >= F.lit(MIN_TRIP_DISTANCE_MI))
            & (F.col("trip_distance") <= F.lit(MAX_TRIP_DISTANCE_MI)),
        ),
        (
            "Invalid trip duration",
            (F.col("duration_min") >= F.lit(MIN_DURATION_MIN))
            & (F.col("duration_min") <= F.lit(MAX_DURATION_MIN)),
        ),
        (
            "Impossible average speed (>80 mph)",
            F.col("avg_speed_mph") <= F.lit(MAX_AVG_SPEED_MPH),
        ),
    ]

    # Single-pass cascade flags to count exact drops per rule cleanly
    cum_cond = F.lit(True)
    flag_exprs = [F.count(F.lit(1)).alias("raw_count")]
    for idx, (_, cond) in enumerate(rules):
        prev_cond = cum_cond
        cum_cond = cum_cond & cond
        flag_exprs.append(
            F.sum(F.when(prev_cond & (~cond | cond.isNull()), 1).otherwise(0)).alias(f"drop_{idx}")
        )
    flag_exprs.append(F.sum(F.when(cum_cond, 1).otherwise(0)).alias("after_rules"))

    counts = df.agg(*flag_exprs).collect()[0].asDict()
    after_rules = int(counts["after_rules"])

    # Apply combined validity filter
    valid_df = df.filter(cum_cond)

    # 3. Missing-value imputation
    valid_df = valid_df.fillna(
        {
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
    ).withColumn(
        "passenger_count",
        F.when(F.col("passenger_count") <= 0, F.lit(1)).otherwise(F.col("passenger_count").cast(IntegerType())),
    )

    # 4. Deduplication on composite trip key
    dedup_df = valid_df.dropDuplicates(DEDUP_COLUMNS)
    final_valid_count = dedup_df.count()
    dup_dropped = after_rules - final_valid_count

    audit_steps = [
        {"step_order": 0, "stage": "Raw records ingested", "records_dropped": 0, "records_remaining": total_raw}
    ]
    running = total_raw
    for idx, (label, _) in enumerate(rules):
        dropped = int(counts[f"drop_{idx}"])
        running -= dropped
        audit_steps.append(
            {
                "step_order": idx + 1,
                "stage": label,
                "records_dropped": dropped,
                "records_remaining": running,
            }
        )
    audit_steps.append(
        {
            "step_order": len(rules) + 1,
            "stage": "Duplicate records removed",
            "records_dropped": dup_dropped,
            "records_remaining": final_valid_count,
        }
    )
    audit_steps.append(
        {
            "step_order": len(rules) + 2,
            "stage": "Valid Trips retained",
            "records_dropped": 0,
            "records_remaining": final_valid_count,
        }
    )
    (GOLD_DIR / "data_quality_audit.json").write_text(
        json.dumps(audit_steps, indent=2), encoding="utf-8"
    )

    # 5. Feature engineering + Zone enrichment (broadcast join)
    zones = spark.read.csv(str(RAW_DIR / "taxi_zone_lookup.csv"), header=True, inferSchema=True)
    pu_zones = zones.select(
        F.col("LocationID").cast(IntegerType()).alias("PULocationID"),
        F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("pickup_borough"),
        F.coalesce(F.col("Zone"), F.lit("Unknown")).alias("pickup_zone"),
    )
    do_zones = zones.select(
        F.col("LocationID").cast(IntegerType()).alias("DOLocationID"),
        F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("dropoff_borough"),
        F.coalesce(F.col("Zone"), F.lit("Unknown")).alias("dropoff_zone"),
    )

    enriched_df = (
        dedup_df.join(F.broadcast(pu_zones), on="PULocationID", how="left")
        .join(F.broadcast(do_zones), on="DOLocationID", how="left")
        .fillna(
            {
                "pickup_borough": "Unknown",
                "pickup_zone": "Unknown",
                "dropoff_borough": "Unknown",
                "dropoff_zone": "Unknown",
            }
        )
        .withColumn("pickup_month", F.month("tpep_pickup_datetime"))
        .withColumn("pickup_date", F.to_date("tpep_pickup_datetime"))
        .withColumn("pickup_hour", F.hour("tpep_pickup_datetime"))
        .withColumn("pickup_dow", F.dayofweek("tpep_pickup_datetime"))
        .withColumn(
            "is_peak_window",
            F.col("pickup_dow").isin(list(SPARK_WEEKDAYS))
            & F.col("pickup_hour").isin(list(PEAK_HOURS)),
        )
        .withColumn("fare_per_mile", F.col("fare_amount") / F.col("trip_distance"))
        .withColumn(
            "credit_card_tip_rate",
            F.when(
                F.col("payment_type") == F.lit(PAYMENT_TYPE_CREDIT_CARD),
                F.col("tip_amount") / F.col("fare_amount"),
            ),
        )
    )

    silver_path = str(PROCESSED_DIR / "yellow_trips_silver")
    (
        enriched_df.write.mode("overwrite")
        .partitionBy("pickup_month")
        .parquet(silver_path)
    )

    elapsed = time.perf_counter() - t0
    print(
        f"[done] Silver layer written to {silver_path} | "
        f"Valid Trips: {final_valid_count:,} / {total_raw:,} "
        f"({100.0 * final_valid_count / total_raw:.2f}% retained) in {elapsed:.1f}s"
    )
    spark.stop()


if __name__ == "__main__":
    run_preprocessing()
