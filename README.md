<p align="center">
  <a href="https://contrastdb.com/lakeserve?utm_source=lakeserve-benchmarks&utm_medium=readme">
    <img src="docs/assets/lakeserve-banner.svg" alt="Contrast Lakeserve" width="100%">
  </a>
</p>

<h1 align="center">Lakeserve benchmarks</h1>

<p align="center">
  Lakeserve against ClickHouse, DuckDB, Databricks and Snowflake on TPC-H, TPC-DS and ClickBench.
</p>

<p align="center">
  <a href="https://contrastdb.com/bench"><strong>Results</strong></a> ·
  <a href="https://contrastdb.com/bench/methodology.html">Methodology</a> ·
  <a href="REPRODUCE.md">Reproduce</a> ·
  <a href="https://github.com/contrastdata/lakeserve">Lakeserve</a>
</p>

## What's measured

- **Benchmarks:** TPC-H and TPC-DS at scale factor 1, 10, 100 and 1000, and ClickBench.
- **Hardware:** one 64-vCPU machine per engine, and a cluster of about the same size.
- **Data:** Iceberg tables in S3. ClickHouse also runs on its own MergeTree storage; Snowflake and Databricks query
  their own managed tables.
- **Protocol:** cold, with every cache emptied, then warm. Result caches are off everywhere.

The other engines' figures on the site are computed from the per-statement times in
[`results/statements/`](results/statements/). Lakeserve's are those of its latest nightly run (SF 1000: weekly) of each suite and scale
([nightly/README.md](nightly/README.md)), which the page reads from where the Nightly workflow publishes them.

## Build the site

```bash
python3 site/build.py --serve                        # build the site and serve it locally
python3 site/build.py --print tpcds 1000 multi warm  # print one comparison
```

## Repository

```text
results/statements/  every timed statement, one CSV per benchmark, scale factor and engine setup
site/                the site and the build that computes every figure
harness/             the runner, the statement generators and the results format
queries/             the statements each engine ran
scripts/             machine setup, data loading and the run scripts (see REPRODUCE.md)
```

---

Not audited TPC-H or TPC-DS results, and not comparable to published ones. TPC-H and TPC-DS are trademarks of the Transaction Processing Performance Council. The [methodology](https://contrastdb.com/bench/methodology.html) lists the hardware, the settings, and every statement an engine failed or timed out on.
