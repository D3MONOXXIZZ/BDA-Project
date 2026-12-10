"""Download NYC TLC Yellow Taxi Jan-Jun 2024 Parquet files, zone lookup, and GeoJSON.

Creates:
  - data/raw/yellow_tripdata_2024-01.parquet .. 2024-06.parquet
  - data/raw/taxi_zone_lookup.csv
  - data/raw/nyc_taxi_zones.geojson
  - data/sample/yellow_tripdata_2024_sample.parquet (~50k rows across all 6 months, <10 MB)
  - data/sample/taxi_zone_lookup.csv
  - data/sample/dataset_manifest.json (row counts, byte sizes, SHA-256 checksums)
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import requests
from tqdm import tqdm

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    GOLD_DIR,
    RAW_DIR,
    SAMPLE_DIR,
    STUDY_MONTHS,
    STUDY_YEAR,
    TLC_BASE_URL,
    ZONE_GEOJSON_FALLBACK_URL,
    ZONE_GEOJSON_URL,
    ZONE_LOOKUP_URL,
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(
    url: str, dest: Path, desc: str | None = None, max_retries: int = 8
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[skip] {dest.name} already exists ({dest.stat().st_size / 1e6:.2f} MB)")
        return dest

    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, max_retries + 1):
        existing = tmp.stat().st_size if tmp.exists() else 0
        headers = {"Range": f"bytes={existing}-"} if existing > 0 else {}
        try:
            with requests.get(url, stream=True, headers=headers, timeout=60) as resp:
                if resp.status_code == 416:
                    # Already fully downloaded
                    tmp.replace(dest)
                    return dest
                resp.raise_for_status()
                is_partial = resp.status_code == 206
                mode = "ab" if is_partial else "wb"
                if not is_partial:
                    existing = 0
                content_len = int(resp.headers.get("content-length", 0))
                total = (existing + content_len) if content_len > 0 else None
                with tmp.open(mode) as f, tqdm(
                    total=total,
                    initial=existing,
                    unit="B",
                    unit_scale=True,
                    desc=desc or dest.name,
                ) as pbar:
                    for chunk in resp.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                            pbar.update(len(chunk))
            if total is None or tmp.stat().st_size >= total:
                tmp.replace(dest)
                return dest
            raise IOError(
                f"Incomplete download: {tmp.stat().st_size} / {total} bytes"
            )
        except requests.HTTPError as exc:
            if exc.response is not None and 400 <= exc.response.status_code < 500:
                raise
            wait = min(2**attempt, 20)
            print(
                f"[retry {attempt}/{max_retries}] {dest.name} HTTP error "
                f"({exc}): retrying in {wait}s..."
            )
            if attempt == max_retries:
                raise
            time.sleep(wait)
        except Exception as exc:
            wait = min(2**attempt, 20)
            print(
                f"[retry {attempt}/{max_retries}] {dest.name} interrupted "
                f"({type(exc).__name__}): retrying in {wait}s..."
            )
            if attempt == max_retries:
                raise
            time.sleep(wait)
    return dest


def download_geojson(dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[skip] {dest.name} already exists ({dest.stat().st_size / 1e6:.2f} MB)")
        return dest

    for url in (ZONE_GEOJSON_URL, ZONE_GEOJSON_FALLBACK_URL):
        try:
            print(f"[fetch] Trying GeoJSON: {url}")
            download_file(url, dest, desc="nyc_taxi_zones.geojson")
            # Validate JSON structure
            data = json.loads(dest.read_text(encoding="utf-8"))
            if data.get("type") == "FeatureCollection" and len(data.get("features", [])) > 200:
                print(f"[ok] Valid GeoJSON with {len(data['features'])} features")
                return dest
            dest.unlink(missing_ok=True)
        except Exception as exc:
            print(f"[warn] GeoJSON source failed ({url}): {exc}")
            dest.unlink(missing_ok=True)
    raise RuntimeError("All NYC Taxi Zone GeoJSON sources failed.")


def build_sample_and_manifest(parquet_files: list[Path]) -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict = {
        "study_year": STUDY_YEAR,
        "study_months": STUDY_MONTHS,
        "total_raw_rows": 0,
        "total_raw_bytes": 0,
        "files": [],
    }

    sample_frames: list[pd.DataFrame] = []
    rows_per_month = 8500  # ~51k rows total across 6 months (~2-3 MB Parquet)

    for p in parquet_files:
        pf = pq.ParquetFile(p)
        nrows = pf.metadata.num_rows
        nbytes = p.stat().st_size
        checksum = sha256_file(p)
        manifest["total_raw_rows"] += nrows
        manifest["total_raw_bytes"] += nbytes
        manifest["files"].append(
            {
                "filename": p.name,
                "rows": nrows,
                "bytes": nbytes,
                "sha256": checksum,
            }
        )
        # Read first row group and take deterministic sample
        df_chunk = pf.read_row_group(0).to_pandas()
        n_take = min(rows_per_month, len(df_chunk))
        sample_frames.append(df_chunk.sample(n=n_take, random_state=42))

    sample_df = pd.concat(sample_frames, ignore_index=True)
    sample_path = SAMPLE_DIR / f"yellow_tripdata_{STUDY_YEAR}_sample.parquet"
    sample_df.to_parquet(sample_path, index=False)
    print(
        f"[ok] Saved committed sample: {sample_path.name} "
        f"({len(sample_df):,} rows, {sample_path.stat().st_size / 1e6:.2f} MB)"
    )

    manifest["sample_file"] = {
        "filename": sample_path.name,
        "rows": len(sample_df),
        "bytes": sample_path.stat().st_size,
    }
    manifest_path = SAMPLE_DIR / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(
        f"[ok] Manifest written: {manifest['total_raw_rows']:,} total raw rows "
        f"({manifest['total_raw_bytes'] / 1e6:.1f} MB)"
    )


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

    parquet_files: list[Path] = []
    for month in STUDY_MONTHS:
        fname = f"yellow_tripdata_{STUDY_YEAR}-{month:02d}.parquet"
        url = f"{TLC_BASE_URL}/{fname}"
        dest = RAW_DIR / fname
        download_file(url, dest, desc=fname)
        parquet_files.append(dest)

    zone_csv = download_file(ZONE_LOOKUP_URL, RAW_DIR / "taxi_zone_lookup.csv")
    shutil.copy2(zone_csv, SAMPLE_DIR / "taxi_zone_lookup.csv")
    shutil.copy2(zone_csv, GOLD_DIR / "taxi_zone_lookup.csv")

    geojson = download_geojson(RAW_DIR / "nyc_taxi_zones.geojson")
    shutil.copy2(geojson, GOLD_DIR / "nyc_taxi_zones.geojson")

    build_sample_and_manifest(parquet_files)
    print("\nAll dataset downloads and sample generation completed successfully.")


if __name__ == "__main__":
    main()
