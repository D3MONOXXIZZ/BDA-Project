# Use Medallion layers with Gold-layer serving for Streamlit and statistical analysis

We organize data into Bronze (`data/raw/`), Silver (`data/processed/`), and Gold (`data/gold/`) layers, where Spark writes pre-aggregated analytical tables plus a stratified 500k-row sample to Gold, and Streamlit reads exclusively from Gold.

Querying ~20M Silver rows directly from Streamlit or running repeated SciPy/Pandas distribution plots on the full dataset causes multi-second UI lag and RAM pressure on a 15 GB host. Pre-aggregating KPIs, demand heatmaps, zone totals, and audit metrics in Spark keeps dashboard load times under a second while preserving full-dataset exactness for aggregates and statistical power for inferential tests.

## Considered Options

- **Medallion with Gold-layer serving (chosen)**: Spark computes full-dataset aggregates and a stratified 500k-row sample; Streamlit and EDA plots consume Gold.
- **Direct Silver reads**: Simpler folder layout, but slow interactive filtering and high memory spikes in Python/Streamlit.

## Consequences

- Any new dashboard metric or dimension slice requires adding or updating the corresponding Gold aggregation job in `src/spark_jobs/`.
- `data/gold/` is small enough to inspect quickly and regenerate deterministically from Silver.
