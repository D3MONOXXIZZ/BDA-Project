"""Project-wide configuration, paths, and canonical domain thresholds."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
GOLD_DIR = DATA_DIR / "gold"
SAMPLE_DIR = DATA_DIR / "sample"
FIGURES_DIR = PROJECT_ROOT / "docs" / "figures"

# Study period: NYC Yellow Taxi Jan-Jun 2024
STUDY_YEAR = 2024
STUDY_MONTHS = [1, 2, 3, 4, 5, 6]
STUDY_START = "2024-01-01 00:00:00"
STUDY_END = "2024-07-01 00:00:00"

# Official NYC TLC public endpoints
TLC_BASE_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data"
ZONE_LOOKUP_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
ZONE_GEOJSON_URL = (
    "https://raw.githubusercontent.com/mapbox/mapboxgl-jupyter/master/examples/data/nyc_taxi_zones.geojson"
)
# Fallback NYC Open Data GeoJSON (official TLC Taxi Zones)
ZONE_GEOJSON_FALLBACK_URL = (
    "https://data.cityofnewyork.us/api/geospatial/d3c5-ddgc?method=export&format=GeoJSON"
)

# Domain validity rules (see GLOSSARY.md: Valid Trip vs. Rejected Record)
MIN_FARE_AMOUNT = 0.01
MAX_FARE_AMOUNT = 500.0
MIN_TOTAL_AMOUNT = 0.01
MIN_TRIP_DISTANCE_MI = 0.01
MAX_TRIP_DISTANCE_MI = 100.0
MIN_DURATION_MIN = 1.0
MAX_DURATION_MIN = 180.0
MAX_AVG_SPEED_MPH = 80.0

# Credit Card payment_type code in NYC TLC data dictionary
PAYMENT_TYPE_CREDIT_CARD = 1

# Peak Window: Mon-Fri, 07:00-09:59 and 16:00-19:59
PEAK_HOURS = {7, 8, 9, 16, 17, 18, 19}
# Spark dayofweek: 1=Sun, 2=Mon .. 6=Fri, 7=Sat
SPARK_WEEKDAYS = {2, 3, 4, 5, 6}
# Pandas dt.dayofweek: 0=Mon .. 4=Fri, 5=Sat, 6=Sun
PANDAS_WEEKDAYS = {0, 1, 2, 3, 4}

# Composite deduplication key
DEDUP_COLUMNS = [
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_distance",
    "total_amount",
]

# Gold stratified sample size for detailed NumPy/SciPy statistical tests
GOLD_SAMPLE_ROWS = 500_000

# Benchmark scaling sizes and repetitions
BENCHMARK_ROW_SIZES = [1_000_000, 5_000_000, 10_000_000, 20_000_000]
BENCHMARK_RUNS = 3
