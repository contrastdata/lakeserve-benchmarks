# Lakeserve benchmarks

Lakeserve against ClickHouse, Databricks and Snowflake on TPC-H, TPC-DS and ClickBench, from scale factor 1 to 1000,
cold and warm, on one machine and on a cluster of about the same size.

**Results: [contrastdb.com/bench](https://contrastdb.com/bench)** · [Methodology](https://contrastdb.com/bench/methodology.html) · [How to reproduce](REPRODUCE.md)

Warm, total time to run each suite once (shorter is faster):

<!-- results:start -->
| Benchmark | Hardware | Lakeserve | ClickHouse | ClickHouse on Iceberg | Databricks | Snowflake |
|---|---|--:|--:|--:|--:|--:|
| TPC-H SF=100 | Single node | **6.3 s** | – | 24.8 s | 39.6 s | 26.6 s |
| TPC-H SF=100 | Multi-node | **7.6 s** | 30.8 s | 794 s | 36.7 s | 25.1 s |
| TPC-DS SF=100 | Single node | **26.8 s** | – | 190 s | 145 s | 114 s |
| TPC-DS SF=100 | Multi-node | **34.6 s** | 504 s | 608 s | 143 s | 114 s |
| ClickBench | Single node | **3.8 s** | – | 5.6 s | 29.7 s | 19.3 s |
| ClickBench | Multi-node | **5.4 s** | 8.8 s | 30.9 s | 29.7 s | 19.3 s |
<!-- results:end -->

Every scale factor, the cold protocol, the geometric mean and every statement's time are on the site, which is built
from [`results/statements/`](results/statements/) by [`site/build.py`](site/build.py):

```bash
python3 site/build.py --print tpcds 1000 multi warm   # one comparison, from results/
python3 site/build.py --serve                        # the site, locally
```

Not audited TPC-H or TPC-DS results, and not comparable to published ones. The [methodology](https://contrastdb.com/bench/methodology.html)
lists the hardware, the settings, and every statement an engine failed or timed out on.

## Repository

```text
results/statements/   every timed statement of every run, one CSV per benchmark, scale factor and engine setup
site/                 the site and the build that computes every figure
harness/              the runner (tpcds_bench.py), the statement generators, the results format
queries/              the TPC-DS statements each engine ran and the TPC-H texts (harness/suites.py writes the rest)
scripts/              machine setup, data generation and loading, and the run scripts (REPRODUCE.md)
```
