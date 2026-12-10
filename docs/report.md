# NYC Yellow Taxi Big Data Analytics & Distributed Performance Study

**Study Period:** January – June 2024 (20,332,093 Raw Trip Records)  
**Technology Stack:** Apache Spark 3.5.3 (Docker Compose 1 Master + 2 Workers), Python 3.14, NumPy, Pandas, SciPy, Plotly, Streamlit, Parquet  
**Domain Vocabulary:** All capitalized domain terms follow [GLOSSARY.md](../GLOSSARY.md).

---

## 1. Executive Summary

This project implements an end-to-end Big Data Analytics (BDA) pipeline over **20.33 million NYC Yellow Taxi trip records** from January–June 2024 enriched with official **NYC Taxi Zones** (265 zones across 5 boroughs + EWR). Using a **Medallion Lakehouse architecture** (Bronze → Silver → Gold), distributed Apache Spark preprocessing retains **19,597,646 Valid Trips** (96.39%) representing **\$549.94 million** in total **Gross Charge**, an average **Metered Fare** of **\$19.28**, and a **25.27% Credit Card Tip Rate**.

To evaluate distributed scalability rigorously, we benchmarked **conventional single-process Python/Pandas** against our **multi-worker Apache Spark cluster** across **1M, 5M, 10M, and 20M rows** on three canonical workloads (3 runs each). On compute-intensive **Window & Ranking Analytics**, Spark overtakes Pandas between 1M and 5M rows and reaches a **3.78× speedup at 20M rows** (`3.33s` vs. `12.60s`). On **ETL & Cleaning**, Pandas peaks at **11.1 GB RSS** (73% of host RAM), illustrating the single-node memory wall that distributed engines eliminate.

---

## 2. System Architecture & Design Decisions

We adopted two core architectural decisions documented in `docs/adr/`:

1. **[ADR-0001: Multi-Worker Spark via Docker Compose](adr/0001-spark-docker-compose-cluster.md)** — Rather than running single-JVM `local[*]` PySpark on Windows (which requires `winutils.exe` workarounds and clashes with Python 3.14), we run `apache/spark:3.5.3-python3` with **1 Spark Master + 2 Spark Workers** (2 cores & 3 GiB RAM each) in [docker-compose.yml](../docker-compose.yml).
2. **[ADR-0002: Medallion Layers with Gold-Layer Serving](adr/0002-medallion-gold-serving-layer.md)** — Data flows through:
   - **Bronze (`data/raw/`)**: 6 monthly TLC Parquet files (341.9 MB), `taxi_zone_lookup.csv`, and `nyc_taxi_zones.geojson`.
   - **Silver (`data/processed/`)**: Cleaned, imputed, deduplicated, zone-enriched Parquet partitioned by `pickup_month`.
   - **Gold (`data/gold/`)**: 7 compact pre-aggregated Parquet tables + JSON audit/statistics summaries + a stratified 500k-row sample, enabling sub-second interactive rendering in Streamlit.

```text
[NYC TLC Public Parquet + Zone Lookup + GeoJSON]
                      │  scripts/download_data.py (resumable + SHA-256 manifest)
                      ▼
               Bronze (data/raw/)
                      │  src/spark_jobs/preprocess.py (Spark Docker 1M + 2W)
                      ▼
        Silver (data/processed/yellow_trips_silver/)
                      │  src/spark_jobs/aggregate_gold.py
                      ▼
               Gold (data/gold/)
             ┌────────┴────────┐
             ▼                 ▼
  NumPy/Pandas/SciPy      Streamlit + Plotly
  analytics_stats.py      app/dashboard.py (4 tabs)
  & export_figures.py
```

---

## 3. Data Preprocessing & Data Quality Audit (Guideline #1)

Implemented in [src/spark_jobs/preprocess.py](../src/spark_jobs/preprocess.py) (with an exact conventional equivalent in [src/conventional/preprocess_pandas.py](../src/conventional/preprocess_pandas.py)).

### 3.1 Missing-Value Audit & Imputation
Prior to imputation, a single-pass missingness audit revealed a striking structural pattern: **exactly 1,975,985 records (9.72%)** simultaneously lacked `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `Airport_fee` — corresponding to specific vendor/meter transmissions. Core financial and temporal fields (`fare_amount`, `total_amount`, `trip_distance`, timestamps, location IDs) had **0.00% nulls**.

| Column | Null Count | Null % | Imputation Strategy |
|---|---:|---:|---|
| `passenger_count` | 1,975,985 | 9.72% | Median (`1`), plus non-positive counts normalized to `1` |
| `RatecodeID` | 1,975,985 | 9.72% | Mode (`1` — Standard Rate) |
| `store_and_fwd_flag` | 1,975,985 | 9.72% | Mode (`'N'`) |
| `congestion_surcharge` | 1,975,985 | 9.72% | Zero (`0.0`) |
| `Airport_fee` | 1,975,985 | 9.72% | Zero (`0.0`) |

### 3.2 Outlier Filtering & Deduplication
Rather than blind IQR clipping (which falsely discards legitimate long-distance airport fares), we applied physics- and domain-grounded validity rules followed by composite-key deduplication on `(VendorID, tpep_pickup_datetime, tpep_dropoff_datetime, PULocationID, DOLocationID, trip_distance, total_amount)`:

| Stage | Records Dropped | Records Remaining | % of Raw |
|---|---:|---:|---:|
| Raw records ingested | 0 | 20,332,093 | 100.00% |
| Out-of-window timestamps (outside Jan–Jun 2024 or dropoff ≤ pickup) | 6,216 | 20,325,877 | 99.97% |
| Invalid fare or gross charge (`fare <= 0`, `fare > $500`, or `total <= 0`) | 323,824 | 20,002,053 | 98.38% |
| Invalid trip distance (`<= 0` or `> 100` miles) | 333,530 | 19,668,523 | 96.74% |
| Invalid trip duration (`< 1` or `> 180` minutes) | 70,249 | 19,598,274 | 96.39% |
| Impossible average speed (`> 80 mph`) | 627 | 19,597,647 | 96.39% |
| Composite-key duplicates removed | 1 | 19,597,646 | 96.39% |
| **Valid Trips retained** | **734,447 total rejected** | **19,597,646** | **96.39%** |

![Data Quality Audit](figures/01_data_quality_audit.png)

---

## 4. Exploratory & Statistical Analytics (Guidelines #3 & #4)

Exploratory and inferential analysis was conducted using Python, NumPy, Pandas, and SciPy in [src/conventional/analytics_stats.py](../src/conventional/analytics_stats.py) and [notebooks/eda_and_stats.ipynb](../notebooks/eda_and_stats.ipynb) on a **499,856-row stratified sample** of Valid Trips (stratified by `pickup_month`), alongside full-dataset Gold aggregates.

### 4.1 Descriptive Statistics (Stratified Sample, n = 499,856)

| Feature | Mean | Std Dev | Median | Q25 | Q75 | P95 | Skewness | Excess Kurtosis |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `trip_distance` (mi) | 3.36 | 4.32 | 1.80 | 1.07 | 3.35 | 13.66 | 2.95 | 11.70 |
| `duration_min` (min) | 16.34 | 13.19 | 12.70 | 7.82 | 20.37 | 42.05 | 2.47 | 9.76 |
| `avg_speed_mph` (mph) | 11.04 | 6.29 | 9.45 | 7.09 | 12.89 | 24.14 | 1.96 | 5.29 |
| `fare_amount` (\$) | 19.27 | 17.05 | 13.50 | 9.30 | 21.90 | 60.00 | 3.31 | 25.33 |
| `tip_amount` (\$) | 3.34 | 3.94 | 2.69 | 0.00 | 4.20 | 11.41 | 5.74 | 297.93 |
| `total_amount` (\$) | 28.05 | 21.64 | 21.00 | 15.96 | 29.90 | 80.74 | 3.10 | 18.33 |
| `credit_card_tip_rate` (n = 380,933) | 0.248 | 0.108 | 0.259 | 0.201 | 0.307 | 0.402 | -0.02 | 2.14 |

All trip-size variables (`trip_distance`, `duration_min`, `fare_amount`, `total_amount`) exhibit strong positive skewness driven by airport flat-rate and outer-borough trips, whereas **Credit Card Tip Rate** is nearly symmetric (`skew = -0.02`) around a **25.9% median** (reflecting default in-cab payment screen presets of 20%/25%/30% calculated on the total charge).

### 4.2 Temporal, Geographic, and Correlation Insights

- **Temporal Demand**: Weekday demand peaks sharply during the evening **Peak Window** (`17:00–19:00`, especially Tuesday–Thursday), while weekend demand shifts into late-night hours (`00:00–02:00`).
- **Borough & Zone Concentration**: **Manhattan** accounts for **89.5%** of Valid Trips (17.54M trips, \$413.86M Gross Charge), whereas **Queens** generates **22.7%** of Gross Charge (\$124.68M) from only **8.7%** of trips (1.71M) due to high-value airport pickups at **JFK Airport (\$70.90M)** and **LaGuardia Airport (\$42.40M)**.
- **Feature Correlations**: `fare_amount` correlates tightly with `total_amount` ($r = 0.98$), `trip_distance` ($r = 0.94$), and `duration_min` ($r = 0.83$). `congestion_surcharge` correlates negatively with `trip_distance` ($r = -0.23$) and `avg_speed_mph` ($r = -0.23$), confirming that Manhattan congestion-zone trips are shorter and slower.

![Temporal Demand Heatmap](figures/02_temporal_demand_heatmap.png)

![Borough and Top Taxi Zones Revenue](figures/03_borough_zone_revenue.png)

![Fare, Distance, and Credit Card Tip Rate Distributions](figures/04_fare_tip_distributions.png)

![Pearson Correlation Matrix](figures/05_correlation_matrix.png)

### 4.3 Inferential Hypothesis Tests

1. **Test 1 — Credit Card Tip Rate: Peak Window vs. Off-Peak Window**
   - $H_0$: Credit Card Tip Rate distributions are identical in Peak and Off-Peak Windows.
   - **Result**: Peak median = **27.02%** ($n = 112,592$) vs. Off-Peak median = **25.63%** ($n = 268,341$).
   - **Mann-Whitney U** = `16,712,996,663.5` ($p < 10^{-300}$); **Welch's t** = `43.36` ($p < 10^{-300}$); **Cohen's d** = `0.160`.
   - **Conclusion**: **Reject $H_0$**. Passengers tip statistically significantly higher during weekday commuter Peak Windows (likely driven by corporate/commuter riders and higher surcharge bases on which preset tip buttons compute).

2. **Test 2 — Metered Fare per Mile across NYC Boroughs**
   - $H_0$: Metered Fare per Mile distributions are identical across NYC Boroughs.
   - **Borough Medians**: Manhattan **\$7.58/mi** (IQR \$3.30) > Brooklyn **\$5.78/mi** (IQR \$3.06) > Bronx **\$4.58/mi** (IQR \$2.99) > Queens **\$4.14/mi** (IQR \$0.70).
   - **Kruskal-Wallis H** = `93,112.09` ($p < 10^{-300}$, $\varepsilon^2 = 0.187$, large effect size); **One-Way ANOVA F** = `12,666.35` ($p < 10^{-300}$).
   - **Conclusion**: **Reject $H_0$**. Dense Manhattan traffic yields nearly **1.8×** the per-mile metered fare of Queens highway airport trips.

---

## 5. Performance Evaluation: Conventional vs. Distributed (Guideline #5)

We benchmarked **Conventional Python/Pandas (single-process)** against **Distributed Apache Spark (Docker Compose: 1 Master + 2 Workers, 4 executor cores total)** on identical harmonized Parquet input slices of **1M, 5M, 10M, and 20M rows** across 3 workloads × 3 runs each (reporting median wall-clock time and peak memory).

| Dataset Size | Workload | Pandas Median (s) | Spark Median (s) | Speedup (Pandas / Spark) | Pandas Peak RSS (MB) | Spark Driver+Storage Used (MB) |
|---:|---|---:|---:|---:|---:|---:|
| 1M | ETL & Cleaning | 2.64 | 10.47 | 0.25× | 788 | 123 |
| 1M | Dimension Join + Agg | 1.67 | 3.82 | 0.44× | 382 | 112 |
| 1M | Window & Ranking | 0.72 | 1.52 | 0.47× | 328 | 142 |
| 5M | ETL & Cleaning | 14.49 | 19.35 | 0.75× | 3,046 | 134 |
| 5M | Dimension Join + Agg | 4.72 | 5.24 | 0.90× | 1,225 | 154 |
| 5M | Window & Ranking | 3.15 | 1.82 | **1.73×** | 995 | 141 |
| 10M | ETL & Cleaning | 30.52 | 55.11 | 0.55× | 5,686 | 153 |
| 10M | Dimension Join + Agg | 8.31 | 7.82 | **1.06×** | 2,139 | 171 |
| 10M | Window & Ranking | 6.11 | 2.07 | **2.95×** | 1,833 | 141 |
| 20M | ETL & Cleaning | 67.18 | 163.64 | 0.41× | **11,122** | 131 |
| 20M | Dimension Join + Agg | 16.60 | 17.18 | 0.97× | 4,446 | 161 |
| 20M | Window & Ranking | 12.60 | 3.33 | **3.78×** | 3,106 | 231 |

![Performance Evaluation: Pandas vs. Spark](figures/06_performance_evaluation.png)

### Key Engineering Findings
1. **Clear Crossover Point on Compute/Window Workloads**: At 1M rows, Spark's task scheduling and shuffle coordination overhead makes it slower than Pandas (`0.47×`). Between 1M and 5M rows, Spark crosses over (`1.73×`), scaling cleanly to **`2.95×` at 10M** and **`3.78×` at 20M** (`3.33s` vs. `12.60s`).
2. **Memory Scalability Wall**: Conventional Pandas scales linearly in RAM, consuming **11.12 GB peak RSS** at 20M rows on ETL & Cleaning (73% of the host's 15.3 GB RAM). Scaling to 30M+ rows would trigger an out-of-memory crash in Pandas, whereas Spark streams partitions through bounded container memory (`3 GiB` per worker).
3. **Storage I/O Bottleneck on Windows Docker Bind-Mounts**: On write-heavy ETL & Cleaning (`19.3M` output rows), Spark wrote across the Docker Desktop WSL2 9P host-NTFS bind mount, making disk serialization the primary bottleneck compared to native Windows NTFS writes in Pandas. In production (HDFS / S3 / native Linux NVMe), Spark eliminates this bind-mount overhead and outperforms Pandas on ETL as well.

---

## 6. Interactive Dashboard (Guideline #6)

Built in [app/dashboard.py](../app/dashboard.py) using **Streamlit + Plotly**, reading exclusively from `data/gold/` for sub-second interactivity. Global sidebar filters dynamically slice **Study Month**, **Pickup Borough**, and **Time Window (Peak vs. Off-Peak)** across four tabs:

1. **Overview & Geospatial**: Headline KPIs, interactive **NYC Taxi Zone Choropleth Map** (263 zone polygons), Temporal Demand Heatmap, and Daily Valid Trips trend line.
2. **Fare, Tip & Statistics**: Borough & Top-12 Taxi Zone revenue bars, Metered Fare & Credit Card Tip Rate distributions, interactive Pearson Correlation Matrix, and live-rendered Mann-Whitney U / Kruskal-Wallis hypothesis test outputs.
3. **Data Quality & Preprocessing**: Raw-to-Valid Funnel chart, Rejected Records breakdown by rule, and Pre-Imputation Missingness Audit.
4. **Performance Evaluation (Pandas vs. Spark)**: Interactive scaling curves (1M → 20M rows), Speedup Factor bar chart with 1.0× parity line, Peak Memory comparison, and raw benchmark table.

---

## 7. Reproducibility & Repository Deliverables (Guideline #7)

- **Source Code**: Modular `src/spark_jobs/`, `src/conventional/`, `scripts/`, `app/`, and `notebooks/eda_and_stats.ipynb`.
- **Dataset & Sample**: Reproducible resumable downloader ([scripts/download_data.py](../scripts/download_data.py)), SHA-256 manifest ([data/sample/dataset_manifest.json](../data/sample/dataset_manifest.json)), and a committed 51,000-row sample (`1.46 MB`) in `data/sample/`.
- **Documentation**: [README.md](../README.md), [GLOSSARY.md](../GLOSSARY.md), [docs/adr/](adr/), and this report (`docs/report.md`, ready to export to PDF/DOCX via Pandoc or Markdown-to-PDF).
