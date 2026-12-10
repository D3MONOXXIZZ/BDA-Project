"""Distributed Apache Spark benchmark runner (Guideline #5).

Evaluates 3 canonical workloads across [1M, 5M, 10M, 20M] rows x 3 runs each:
  1. etl_cleaning          - Read, validity filter, impute, deduplicate, write Parquet
  2. join_aggregation      - Double zone join + grouped revenue & percentile metrics
  3. window_ranking        - 3-hour rolling borough demand + top-5 zone ranking per borough

Writes results to data/gold/benchmark_spark.json.
"""

from __future__ import annotations

import json
import shutil
import statistics
import sys
import time
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window, functions as F
from pyspark.sql.types import DoubleType, IntegerType, LongType, StringType, TimestampType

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
    STUDY_START,
)


def create_spark() -> SparkSession:
    return (
        SparkSession.builder.appName("NYC-Taxi-Benchmark-Spark")
        .config("spark.sql.parquet.enableVectorizedReader", "true")
        .config("spark.sql.shuffle.partitions", "24")
        .config("spark.sql.adaptive.enabled", "true")
        .getOrCreate()
    )


def get_executor_used_mb(spark: SparkSession) -> float:
    """Return total used memory (MB) across driver & executors via Spark JVM status."""
    try:
        mem_status = spark.sparkContext._jsc.sc().getExecutorMemoryStatus()
        # Scala Map[String, (Long, Long)] -> (maxMem, remainingMem)
        total_used_bytes = 0
        it = mem_status.iterator()
        while it.hasNext():
            entry = it.next()
            max_mem = int(entry._2()._1())
            rem_mem = int(entry._2()._2())
            total_used_bytes += max(0, max_mem - rem_mem)
        # Also include driver JVM heap used
        rt = spark._jvm.java.lang.Runtime.getRuntime()
        driver_used = int(rt.totalMemory() - rt.freeMemory())
        return round((total_used_bytes + driver_used) / (1024 * 1024), 1)
    except Exception:
        return 0.0


def workload_etl_cleaning(spark: SparkSession, input_path: Path, tmp_out: Path) -> int:
    if tmp_out.exists():
        shutil.rmtree(tmp_out, ignore_errors=True)
    df = spark.read.parquet(str(input_path))
    df = (
        df.withColumn(
            "duration_min",
            (F.unix_timestamp("tpep_dropoff_datetime") - F.unix_timestamp("tpep_pickup_datetime")) / 60.0,
        )
        .withColumn(
            "avg_speed_mph",
            F.when(F.col("duration_min") > 0, F.col("trip_distance") / (F.col("duration_min") / 60.0)),
        )
        .filter(
            (F.col("tpep_pickup_datetime") >= F.lit(STUDY_START))
            & (F.col("tpep_pickup_datetime") < F.lit(STUDY_END))
            & (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
            & (F.col("fare_amount") >= F.lit(MIN_FARE_AMOUNT))
            & (F.col("fare_amount") <= F.lit(MAX_FARE_AMOUNT))
            & (F.col("total_amount") >= F.lit(MIN_TOTAL_AMOUNT))
            & (F.col("trip_distance") >= F.lit(MIN_TRIP_DISTANCE_MI))
            & (F.col("trip_distance") <= F.lit(MAX_TRIP_DISTANCE_MI))
            & (F.col("duration_min") >= F.lit(MIN_DURATION_MIN))
            & (F.col("duration_min") <= F.lit(MAX_DURATION_MIN))
            & (F.col("avg_speed_mph") <= F.lit(MAX_AVG_SPEED_MPH))
        )
        .fillna(
            {
                "passenger_count": 1.0,
                "RatecodeID": 1.0,
                "store_and_fwd_flag": "N",
                "congestion_surcharge": 0.0,
                "Airport_fee": 0.0,
            }
        )
        .dropDuplicates(DEDUP_COLUMNS)
    )
    df.write.mode("overwrite").parquet(str(tmp_out))
    return spark.read.parquet(str(tmp_out)).count()


def workload_join_aggregation(spark: SparkSession, input_path: Path, zones_df: DataFrame) -> int:
    df = spark.read.parquet(str(input_path))
    pu = zones_df.select(
        F.col("LocationID").cast(IntegerType()).alias("PULocationID"),
        F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("pickup_borough"),
        F.coalesce(F.col("Zone"), F.lit("Unknown")).alias("pickup_zone"),
    )
    do = zones_df.select(
        F.col("LocationID").cast(IntegerType()).alias("DOLocationID"),
        F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("dropoff_borough"),
    )
    agg_df = (
        df.join(F.broadcast(pu), on="PULocationID", how="left")
        .join(F.broadcast(do), on="DOLocationID", how="left")
        .withColumn("pickup_hour", F.hour("tpep_pickup_datetime"))
        .withColumn(
            "cc_tip_rate",
            F.when(
                (F.col("payment_type") == F.lit(PAYMENT_TYPE_CREDIT_CARD)) & (F.col("fare_amount") > 0),
                F.col("tip_amount") / F.col("fare_amount"),
            ),
        )
        .groupBy("pickup_borough", "pickup_zone", "pickup_hour")
        .agg(
            F.count(F.lit(1)).alias("trips"),
            F.sum("total_amount").alias("gross_charge_sum"),
            F.avg("fare_amount").alias("avg_fare"),
            F.percentile_approx("fare_amount", 0.5).alias("p50_fare"),
            F.percentile_approx("fare_amount", 0.95).alias("p95_fare"),
            F.avg("cc_tip_rate").alias("avg_cc_tip_rate"),
        )
    )
    rows = agg_df.collect()
    return len(rows)


def workload_window_ranking(spark: SparkSession, input_path: Path, zones_df: DataFrame) -> int:
    df = spark.read.parquet(str(input_path))
    pu = zones_df.select(
        F.col("LocationID").cast(IntegerType()).alias("PULocationID"),
        F.coalesce(F.col("Borough"), F.lit("Unknown")).alias("pickup_borough"),
        F.coalesce(F.col("Zone"), F.lit("Unknown")).alias("pickup_zone"),
    )
    joined = df.join(F.broadcast(pu), on="PULocationID", how="left")

    # Part A: 3-hour rolling demand per borough
    hourly = (
        joined.withColumn("pickup_date", F.to_date("tpep_pickup_datetime"))
        .withColumn("pickup_hour", F.hour("tpep_pickup_datetime"))
        .groupBy("pickup_borough", "pickup_date", "pickup_hour")
        .agg(F.count(F.lit(1)).alias("trips"), F.sum("total_amount").alias("gross_charge"))
    )
    w_roll = Window.partitionBy("pickup_borough").orderBy("pickup_date", "pickup_hour").rowsBetween(-2, 0)
    rolled = hourly.withColumn("rolling_3h_trips", F.avg("trips").over(w_roll))

    # Part B: Top 5 pickup zones per borough by gross charge
    zone_rev = joined.groupBy("pickup_borough", "pickup_zone").agg(
        F.count(F.lit(1)).alias("trips"),
        F.sum("total_amount").alias("gross_charge"),
    )
    w_rank = Window.partitionBy("pickup_borough").orderBy(F.desc("gross_charge"))
    top5 = zone_rev.withColumn("rnk", F.dense_rank().over(w_rank)).filter(F.col("rnk") <= 5)

    return len(rolled.collect()) + len(top5.collect())


def run_benchmarks() -> None:
    spark = create_spark()
    spark.sparkContext.setLogLevel("WARN")
    bench_dir = PROCESSED_DIR / "benchmark_inputs"
    tmp_out = PROCESSED_DIR / "_tmp_spark_bench"
    zones_df = spark.read.csv(str(RAW_DIR / "taxi_zone_lookup.csv"), header=True, inferSchema=True).cache()
    zones_df.count()  # warm up cluster & cache

    results = []
    workloads = [
        ("etl_cleaning", lambda p: workload_etl_cleaning(spark, p, tmp_out)),
        ("join_aggregation", lambda p: workload_join_aggregation(spark, p, zones_df)),
        ("window_ranking", lambda p: workload_window_ranking(spark, p, zones_df)),
    ]

    for nrows in BENCHMARK_ROW_SIZES:
        in_path = bench_dir / f"rows_{nrows // 1_000_000}M.parquet"
        if not in_path.exists():
            print(f"[skip] Missing benchmark input {in_path}")
            continue
        for wname, fn in workloads:
            times = []
            mems = []
            last_out = 0
            for run_idx in range(1, BENCHMARK_RUNS + 1):
                t0 = time.perf_counter()
                last_out = fn(in_path)
                elapsed = time.perf_counter() - t0
                mem_mb = get_executor_used_mb(spark)
                times.append(elapsed)
                mems.append(mem_mb)
                print(
                    f"[spark] {nrows // 1_000_000}M | {wname:16s} | "
                    f"run {run_idx}/{BENCHMARK_RUNS}: {elapsed:.2f}s (out={last_out:,}, mem={mem_mb:.0f} MB)"
                )
            results.append(
                {
                    "engine": "PySpark (Docker 1M+2W)",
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
        shutil.rmtree(tmp_out, ignore_errors=True)

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    out_file = GOLD_DIR / "benchmark_spark.json"
    out_file.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"[done] Spark benchmark results saved to {out_file}")
    spark.stop()


if __name__ == "__main__":
    run_benchmarks()
