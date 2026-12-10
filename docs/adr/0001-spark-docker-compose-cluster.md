# Use Docker Compose for a multi-worker Apache Spark cluster

We run Apache Spark (1 Master + 2 Workers) via Docker Compose rather than installing PySpark natively on Windows.

Native PySpark on Windows requires `winutils.exe` workarounds, clashes with the host's Python 3.14 installation, and only simulates parallelism via `local[*]` in a single JVM. A Docker Compose cluster gives genuine multi-worker distributed execution, pins a compatible Python/Spark runtime, and lets anyone reproduce the pipeline and benchmarks with one command.

## Considered Options

- **Docker Compose Spark cluster (chosen)**: 1 Master + 2 Workers with shared bind-mounted data volumes.
- **Native Windows PySpark (`local[*]`)**: Lower setup overhead, but fragile on Windows with Python 3.14 and single-JVM only.
- **Hadoop MapReduce (Docker HDFS + YARN)**: Classic batch model, but significantly more boilerplate and slower iteration for analytics workloads.

## Consequences

- Docker Desktop must be running to execute Spark jobs and distributed benchmarks.
- Spark worker memory and CPU limits must be explicitly sized for the host's ~15 GB RAM so the cluster and OS remain stable.
