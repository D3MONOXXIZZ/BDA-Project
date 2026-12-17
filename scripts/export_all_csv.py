"""Stream-convert all Bronze (raw), Silver (cleaned), and Gold Parquet datasets to CSV.

Outputs under data/csv/:
  - data/csv/raw/yellow_tripdata_2024-01.csv .. 2024-06.csv
  - data/csv/cleaned/yellow_trips_cleaned_2024-01.csv .. 2024-06.csv
  - data/csv/gold/*.csv (all 7 Gold analytical tables + benchmarks)

Uses PyArrow streaming writers so memory stays low even on 20M+ rows.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import pyarrow.csv as pcsv
import pyarrow.dataset as ds
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import DATA_DIR, GOLD_DIR, PROCESSED_DIR, RAW_DIR, STUDY_MONTHS, STUDY_YEAR

CSV_DIR = DATA_DIR / "csv"


def parquet_file_to_csv(src: Path, dst: Path) -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    pf = pq.ParquetFile(src)
    total_rows = 0
    with pcsv.CSVWriter(dst, pf.schema_arrow) as writer:
        for batch in pf.iter_batches(batch_size=250_000):
            writer.write_batch(batch)
            total_rows += batch.num_rows
    return total_rows


def parquet_dir_to_csv(src_dir: Path, dst: Path) -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dataset = ds.dataset(src_dir, format="parquet")
    total_rows = 0
    with pcsv.CSVWriter(dst, dataset.schema) as writer:
        for batch in dataset.to_batches(batch_size=250_000):
            writer.write_batch(batch)
            total_rows += batch.num_rows
    return total_rows


def main() -> None:
    t0 = time.perf_counter()

    # 1. Raw monthly Parquet -> CSV
    print("=== Converting Raw (Bronze) Parquet -> CSV ===")
    for m in STUDY_MONTHS:
        src = RAW_DIR / f"yellow_tripdata_{STUDY_YEAR}-{m:02d}.parquet"
        dst = CSV_DIR / "raw" / f"yellow_tripdata_{STUDY_YEAR}-{m:02d}.csv"
        if src.exists():
            n = parquet_file_to_csv(src, dst)
            print(f"[raw]     {dst.name}: {n:,} rows ({dst.stat().st_size / 1e6:.1f} MB)")

    # 2. Cleaned Silver monthly partitions -> CSV
    print("\n=== Converting Cleaned (Silver) Parquet -> CSV ===")
    silver_root = PROCESSED_DIR / "yellow_trips_silver"
    for m in STUDY_MONTHS:
        part_dir = silver_root / f"pickup_month={m}"
        dst = CSV_DIR / "cleaned" / f"yellow_trips_cleaned_{STUDY_YEAR}-{m:02d}.csv"
        if part_dir.exists():
            n = parquet_dir_to_csv(part_dir, dst)
            print(f"[cleaned] {dst.name}: {n:,} rows ({dst.stat().st_size / 1e6:.1f} MB)")

    # 3. Gold analytical Parquet tables -> CSV
    print("\n=== Converting Gold Parquet Tables -> CSV ===")
    gold_csv_dir = CSV_DIR / "gold"
    gold_csv_dir.mkdir(parents=True, exist_ok=True)
    for item in sorted(GOLD_DIR.glob("*.parquet")):
        dst = gold_csv_dir / f"{item.stem}.csv"
        df = pd.read_parquet(item)
        df.to_csv(dst, index=False)
        print(f"[gold]    {dst.name}: {len(df):,} rows ({dst.stat().st_size / 1e6:.2f} MB)")

    print(f"\n[done] All CSV exports completed in {time.perf_counter() - t0:.1f}s -> {CSV_DIR}")


if __name__ == "__main__":
    main()
