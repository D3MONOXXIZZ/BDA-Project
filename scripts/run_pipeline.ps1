<#
.SYNOPSIS
  End-to-end orchestrator for the NYC Taxi Big Data Analytics pipeline.
.DESCRIPTION
  Runs:
    1. Data download (Jan-Jun 2024 Parquet, zone lookup, GeoJSON, sample)
    2. Docker Compose Spark cluster startup (1 Master + 2 Workers)
    3. PySpark Bronze -> Silver preprocessing & Data Quality Audit
    4. PySpark Silver -> Gold aggregations & 500k stratified sample
    5. NumPy/Pandas/SciPy statistical analysis
    6. Conventional Pandas vs. Distributed PySpark benchmarks (1M-20M rows)
    7. Static report figures export to docs/figures/
#>

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "=== Step 1: Download NYC TLC Jan-Jun 2024 Dataset ===" -ForegroundColor Cyan
python scripts/download_data.py

Write-Host "`n=== Step 2: Start Apache Spark Docker Cluster (1 Master + 2 Workers) ===" -ForegroundColor Cyan
docker compose up -d
Start-Sleep -Seconds 6

Write-Host "`n=== Step 3: PySpark Bronze -> Silver Preprocessing ===" -ForegroundColor Cyan
docker compose exec -T spark-master /opt/spark/bin/spark-submit `
  --master spark://spark-master:7077 `
  --driver-memory 1500m `
  --executor-memory 2500m `
  --total-executor-cores 4 `
  /opt/project/src/spark_jobs/preprocess.py

Write-Host "`n=== Step 4: PySpark Silver -> Gold Aggregations ===" -ForegroundColor Cyan
docker compose exec -T spark-master /opt/spark/bin/spark-submit `
  --master spark://spark-master:7077 `
  --driver-memory 1500m `
  --executor-memory 2500m `
  --total-executor-cores 4 `
  /opt/project/src/spark_jobs/aggregate_gold.py

Write-Host "`n=== Step 5: NumPy/Pandas/SciPy Statistical Analysis ===" -ForegroundColor Cyan
python src/conventional/analytics_stats.py

Write-Host "`n=== Step 6: Performance Evaluation (Pandas vs. PySpark) ===" -ForegroundColor Cyan
python src/conventional/benchmark_pandas.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit `
  --master spark://spark-master:7077 `
  --driver-memory 1500m `
  --executor-memory 2500m `
  --total-executor-cores 4 `
  /opt/project/src/spark_jobs/benchmark_spark.py
python -c "from src.conventional.benchmark_pandas import merge_benchmarks; merge_benchmarks()"

Write-Host "`n=== Step 7: Export Static Report Figures ===" -ForegroundColor Cyan
python src/conventional/export_figures.py

Write-Host "`nPipeline complete! Launch the interactive dashboard with:" -ForegroundColor Green
Write-Host "  streamlit run app/dashboard.py" -ForegroundColor Yellow
