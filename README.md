# NYC Yellow Taxi Big Data Analytics & Distributed Performance Study

An end-to-end Big Data Analytics (BDA) pipeline analyzing **~20 million NYC Yellow Taxi trip records (Jan–Jun 2024)** enriched with official **NYC Taxi Zones**, comparing conventional single-process Python/Pandas against a multi-worker **Apache Spark (PySpark) Docker Compose cluster**, and surfacing insights through a **4-tab Streamlit + Plotly interactive dashboard**.

## Project Guidelines Coverage

| # | Guideline | Implementation |
|---|---|---|
| 1 | **Data Preprocessing** (cleaning, transformation, missing values, duplicates, outliers) | `src/spark_jobs/preprocess.py` & `src/conventional/preprocess_pandas.py` with full **Data Quality Audit** and **Missingness Audit** |
| 2 | **Data Processing** (Apache Spark) | 1 Spark Master + 2 Spark Workers in `docker-compose.yml` (`apache/spark:3.5.3-python3`) |
| 3 | **Data Analytics** (Python, NumPy, Pandas) | `src/conventional/analytics_stats.py` & `notebooks/eda_and_stats.ipynb` (descriptive stats, skewness/kurtosis, correlation matrix, Mann-Whitney U, Kruskal-Wallis) |
| 4 | **Data Visualization** (min 4 charts) | 6 publication-quality static figures (`docs/figures/`) + interactive NYC Taxi Zone Choropleth Map and Plotly charts |
| 5 | **Performance Evaluation** (conventional vs. distributed) | `benchmark_pandas.py` vs. `benchmark_spark.py` across 1M, 5M, 10M, and 20M rows × 3 workloads × 3 runs each (wall-clock time & peak memory) |
| 6 | **Interactive Dashboard** | 4-tab Streamlit + Plotly dashboard (`app/dashboard.py`) serving pre-aggregated Gold tables |
| 7 | **Documentation** | `docs/report.md`, `GLOSSARY.md`, `docs/adr/`, committed dataset sample (`data/sample/`), and Git repository |

## Architecture (Medallion Lakehouse)

```text
Bronze (data/raw/)        -->  Silver (data/processed/)        -->  Gold (data/gold/)
6 monthly TLC Parquet          Cleaned, imputed, deduplicated       Pre-aggregated KPIs, heatmaps,
+ taxi_zone_lookup.csv         Parquet partitioned by month         zone/route totals, audit logs,
+ nyc_taxi_zones.geojson       (PySpark Docker Cluster)             benchmarks & 500k stratified sample
                                                                              |
                                                                              v
                                                              Streamlit Dashboard + EDA Report
```

See [GLOSSARY.md](GLOSSARY.md) for canonical domain definitions and [docs/adr/](docs/adr/) for architecture decision records.

## Quickstart

### 1. Prerequisites
- Python 3.10+ (`pip install -r requirements.txt`)
- Docker Desktop (for the multi-worker Apache Spark cluster)

### 2. Download the Dataset
```powershell
python scripts/download_data.py
```
This fetches Jan–Jun 2024 NYC Yellow Taxi Parquet files (~340 MB), `taxi_zone_lookup.csv`, and `nyc_taxi_zones.geojson` into `data/raw/` (excluded from Git), and verifies checksums in `data/sample/dataset_manifest.json`. A small `<10 MB` sample is already committed in `data/sample/` for quick testing.

### 3. Run the Full Pipeline
```powershell
.\scripts\run_pipeline.ps1
```
Or run individual stages:
```powershell
# Start Spark cluster (Web UI at http://localhost:8080)
docker compose up -d

# Bronze -> Silver preprocessing & Silver -> Gold aggregations
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 /opt/project/src/spark_jobs/preprocess.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 /opt/project/src/spark_jobs/aggregate_gold.py

# Statistical analysis & static figures
python src/conventional/analytics_stats.py
python src/conventional/export_figures.py

# Performance benchmarks (Pandas vs. Spark)
python src/conventional/benchmark_pandas.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master spark://spark-master:7077 /opt/project/src/spark_jobs/benchmark_spark.py
```

### 4. Launch the Interactive Dashboard
```powershell
streamlit run app/dashboard.py
```

## Repository Layout
```text
├── GLOSSARY.md                      # Canonical domain vocabulary
├── docker-compose.yml               # Apache Spark cluster (1 Master + 2 Workers)
├── requirements.txt
├── scripts/
│   ├── download_data.py             # Resumable TLC dataset fetcher + sample generator
│   └── run_pipeline.ps1             # End-to-end pipeline orchestrator
├── src/
│   ├── config.py                    # Shared paths & domain validity thresholds
│   ├── spark_jobs/                  # PySpark preprocessing, Gold aggregations, benchmark
│   └── conventional/                # Pandas preprocessing, NumPy/SciPy stats, figures, benchmark
├── notebooks/
│   └── eda_and_stats.ipynb          # Exploratory & inferential statistics notebook
├── app/
│   └── dashboard.py                 # 4-tab Streamlit + Plotly dashboard
├── data/
│   ├── sample/                      # Committed <10 MB sample + SHA-256 manifest
│   └── gold/                        # Pre-aggregated analytical tables & benchmark results
└── docs/
    ├── adr/                         # Architecture Decision Records
    ├── figures/                     # Exported static PNG charts
    └── report.md                    # Complete BDA project report
```
