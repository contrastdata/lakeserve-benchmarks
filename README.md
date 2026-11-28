<p align="center">
  <img src="docs/assets/lakeserve-benchmarks-banner.svg" alt="Contrast Lakeserve Benchmarks" width="100%">
</p>

<h1 align="center">Contrast Lakeserve Benchmarks</h1>

<p align="center">
  How Lakeserve compares with ClickHouse, Databricks SQL and Snowflake on TPC-DS,<br>
  with every query, reference answer, raw run and written record.
</p>

<p align="center">
  <a href="#highlights">Highlights</a> ·
  <a href="#same-data-on-s3">Same data on S3</a> ·
  <a href="#tpc-ds-1-tb-sf1000">TPC-DS 1 TB</a> ·
  <a href="#tpc-ds-100-gb-sf100">100 GB</a> ·
  <a href="#many-users-at-once">Many users</a> ·
  <a href="#snowflake">Snowflake</a> ·
  <a href="#correctness">Correctness</a> ·
  <a href="#how-it-was-measured">Method</a>
</p>

---

## Highlights

**×** shows how many times faster or cheaper Lakeserve is. Every figure comes from a recorded run in this repo, and the full tables below include the comparisons Lakeserve loses.

| | Result |
|---|---|
| **Same Iceberg data, same machine** | Lakeserve is **8.4× faster than ClickHouse** on a typical query and up to **20×** on a single one. Both read the same Iceberg table in S3 from one 4-vCPU AWS machine each. |
| **TPC-DS 1 TB on the same Iceberg data** | With both engines reading the same Iceberg tables in S3 at the same price, Lakeserve finishes the whole suite **9× faster** than ClickHouse (9 min vs 82 min), is **1.6× faster** on a typical query and costs **8.5× less** per run. |
| **vs Databricks, on its own loaded copy** | Lakeserve is **5.5× faster** than a Databricks Small warehouse on a typical query, on a machine that costs **1/36** as much per hour. |
| **TPC-DS 100 GB vs Databricks** | At the same hourly price, Lakeserve is **8.5× faster** on a typical query and **5.9× faster** on the whole suite. |
| **TPC-DS cost** | A full 100 GB run costs **12–36× less** on Lakeserve than on Databricks (Medium to X-Large). At 1 TB it costs **3.4–6.3× less**. |
| **Big joins at 1 TB** | Against ClickHouse, q95 runs **435× faster** (1.4 s vs 609 s), q14b **53×** (28 s vs 25 min) and q67 **8.5×**. |
| **TPC-DS 1 TB vs ClickHouse** | At the same price, Lakeserve finishes the whole suite **5.4× faster** (9 min vs 49 min) and **5.1× cheaper**. |
| **TPC-DS 1 TB vs Databricks X-Large** | Databricks X-Large costs 3.7× more per hour, and Lakeserve is still **2.9× faster** on a typical query and **6.0× cheaper** per run. |
| **Many users** | Lakeserve handles **1.9× the dashboard queries per hour** of ClickHouse at the same price, and its slowest 5% of queries finish **2.4× sooner**. |
| **vs Snowflake** | Lakeserve is **1.5–1.8× faster** than a Snowflake Large warehouse, at **1/6** of the hourly price. |

**How to read this:**
- **Typical query** is the geometric mean of the per-query times. It's the time an ordinary query takes, and one huge query can't skew it.
- **Whole suite** is the total time to run every query once.
- **Cost** is time multiplied by the hourly price.
- **Warm** means the data has already been read once, so each engine's data caches are full. No engine was allowed to return a cached result. Numbers are warm unless a table says cold.

## Same data on S3

These comparisons give every engine the same Iceberg data in S3 that Lakeserve reads, with no loading step.

### TPC-DS on Iceberg: Lakeserve vs ClickHouse

ClickHouse 26.11 reads Lakeserve's Iceberg tables through `IcebergS3`, on one m8gd.16xlarge with a 2 TB NVMe cache. Lakeserve runs on 4 workers at about the same price. Each × shows how many times faster or cheaper Lakeserve is.

| | 100 GB: Lakeserve | 100 GB: ClickHouse | 1 TB: Lakeserve | 1 TB: ClickHouse |
|---|--:|--:|--:|--:|
| Typical query, warm | **0.275 s** | 0.455 s (1.65×) | **2.08 s** | 3.26 s (1.6×) |
| Whole suite, warm | **50 s** | 197 s (3.9×) | **548 s** | 4,936 s (9.0×) |
| Typical query, cold | **0.455 s** | 0.642 s (1.4×) | **2.38 s** | 3.87 s (1.6×) |
| Cost per suite | **$0.055** | $0.20 (3.7×) | **$0.60** | $5.06 (8.5×) |

ClickHouse's answers, and the 9 queries it can't run, were the same as on its own storage. Reading Iceberg makes ClickHouse 1.4–1.5× slower on a typical query than when it reads its own MergeTree tables. Record: [2026-11-28 ClickHouse on Iceberg](reports/2026-11-28-tpcds-clickhouse-on-iceberg.md).

### The Iceberg race: dashboard questions

Ten dashboard questions run over 100M product events and 553k users, stored as one Iceberg table in S3. Lakeserve, ClickHouse and DuckDB each read that same table. Databricks reads its own loaded copy of it. Each engine runs alone, one query at a time, and the figure is the median of 5 rounds after one warm-up round. Every engine returned the same answer on all ten questions. This is the race on the compare page, recorded on 2026-11-20.

| Question | Lakeserve | ClickHouse | DuckDB | Databricks Small |
|---|--:|--:|--:|--:|
| 2025 attrition by department | **42 ms** | 847 ms (20×) | 223 ms (5.3×) | 895 ms (21×) |
| One week of tool errors | **74 ms** | 975 ms (13×) | 296 ms (4.0×) | 932 ms (13×) |
| Team seats by country | **174 ms** | 2,155 ms (12×) | 359 ms (2.1×) | 918 ms (5.3×) |
| Time off by location | **71 ms** | 804 ms (11×) | 241 ms (3.4×) | 975 ms (14×) |
| Revenue by campaign | **193 ms** | 1,806 ms (9.4×) | 416 ms (2.2×) | 1,065 ms (5.5×) |
| Ads cohort of one week | **176 ms** | 1,576 ms (9.0×) | 581 ms (3.3×) | 1,156 ms (6.6×) |
| Engagement by department and year | **114 ms** | 862 ms (7.5×) | 236 ms (2.1×) | 955 ms (8.3×) |
| Model spend | **536 ms** | 3,374 ms (6.3×) | 708 ms (1.3×) | 1,016 ms (1.9×) |
| Agent spend by plan | **646 ms** | 3,803 ms (5.9×) | 810 ms (1.3×) | 1,009 ms (1.6×) |
| Events by type | **976 ms** | 1,825 ms (1.9×) | 1,168 ms (1.2×) | 1,493 ms (1.5×) |
| **Typical query** | | **8.4×** slower | **2.3×** slower | **5.5×** slower |
| **All ten, total** | **3.0 s** | 18.0 s (6.0×) | 5.0 s (1.7×) | 10.4 s (3.5×) |

| Engine | Machine | $/h |
|---|---|--:|
| Lakeserve | AWS m8gd.xlarge (4 vCPUs, NVMe cache), Glue Iceberg REST catalog | 0.23 |
| ClickHouse 25.8 | AWS m8gd.xlarge, `icebergS3` | 0.23 |
| DuckDB | 4 threads on an AWS m8g.xlarge, iceberg extension through Glue | 0.18 |
| Databricks | Serverless SQL Small, its own loaded copy | 8.40 |

Snowflake was part of the race but its login had expired at recording time, so it has no times. The raw recording is in [`reports/raw/2026-11-20-iceberg-race.json`](reports/raw/2026-11-20-iceberg-race.json).

> [!NOTE]
> In the TPC-DS tables below, ClickHouse reads its own MergeTree storage on local NVMe. That's its best case and the tougher comparison for Lakeserve. The rows marked "on Iceberg" read the same S3 data that Lakeserve does.

## TPC-DS 1 TB (SF1000)

Each × compares a row with Lakeserve on 4 workers.

| Engine | $/h | Typical query | Whole suite | Cost per suite |
|---|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | **2.08 s** | **548 s** | **$0.60** |
| **Lakeserve, 8 workers** | 7.61 | **1.18 s** (1.8× faster) | **267 s** (2.1× faster) | **$0.56** |
| **Lakeserve, 16 workers** | 15.00 | **0.71 s** (2.9× faster) | **151 s** (3.6× faster) | **$0.63** |
| ClickHouse | 3.69 | 2.17 s (1.04× slower) | 2,955 s (5.4× slower) | $3.03 (5.1× more) |
| ClickHouse on Iceberg | 3.69 | 3.26 s (1.6× slower) | 4,936 s (9.0× slower) | $5.06 (8.5× more) |
| Databricks Medium | 16.80 | 3.31 s (1.6× slower) | 439 s (1.25× faster) | $2.05 (3.4× more) |
| Databricks Large | 28.00 | 2.42 s (1.16× slower) | 301 s (1.8× faster) | $2.34 (3.9× more) |
| Databricks X-Large | 56.00 | 2.04 s (1.02× faster) | 242 s (2.3× faster) | $3.76 (6.3× more) |

At roughly the same hourly price, the matchups are:
- **4 workers vs ClickHouse:** Lakeserve is 1.04× faster on a typical query and 5.4× faster on the whole suite.
- **16 workers vs Databricks Medium:** Lakeserve is 4.7× faster on a typical query and 2.9× faster on the whole suite.

Adding workers speeds Lakeserve up almost linearly while the cost per suite stays flat at about $0.60. Databricks gets faster with size, but its cost per suite rises.

**Cold start:** with every cache cleared first, a typical query takes 2.38 s on Lakeserve with 4 workers and 2.24 s on ClickHouse with its own storage, so ClickHouse is 1.06× faster here because it reads from local disk. When ClickHouse reads the same Iceberg data from S3, its figure is 3.87 s, and Lakeserve is 1.6× faster. On Databricks the same figure is 2.87–3.91 s.

## TPC-DS 100 GB (SF100)

Each × compares a row with Lakeserve on 4 workers.

| Engine | $/h | Typical query | Whole suite | Cost per suite |
|---|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | **0.275 s** | **50 s** | **$0.055** |
| **Lakeserve, 16 workers** | 15.00 | **0.151 s** (1.8× faster) | **24 s** (2.1× faster) | **$0.10** |
| ClickHouse | 3.69 | 0.321 s (1.17× slower) | 204 s (4.1× slower) | $0.21 (3.8× more) |
| ClickHouse on Iceberg | 3.69 | 0.455 s (1.65× slower) | 197 s (3.9× slower) | $0.20 (3.7× more) |
| Databricks Medium | 16.80 | 1.28 s (4.6× slower) | 144 s (2.9× slower) | $0.67 (12× more) |
| Databricks Large | 28.00 | 1.21 s (4.4× slower) | 133 s (2.7× slower) | $1.03 (19× more) |
| Databricks X-Large | 56.00 | 1.14 s (4.2× slower) | 126 s (2.5× slower) | $1.95 (36× more) |

At the same price, Lakeserve with 16 workers is 8.5× faster than Databricks Medium on a typical query and 5.9× faster on the whole suite. At this size Databricks hardly speeds up with a bigger warehouse: going from Medium to X-Large costs 3.3× more per hour and is only 1.12× faster.

**Cold start:** on its own storage, ClickHouse is 1.37× faster than Lakeserve with 4 workers (0.331 vs 0.455 s per typical query), because it reads local disk. When it reads the same Iceberg data from S3, Lakeserve is 1.4× faster (0.455 vs 0.642 s).

## Many users at once

Simulated BI dashboard users each run a mix of 21 TPC-DS report queries back to back. Lakeserve uses 4 workers and is compared with ClickHouse at the same price.

| | Lakeserve | ClickHouse | × |
|---|--:|--:|--:|
| Queries per hour at saturation, 100 GB | **23.6k** | 13.5k | **1.75×** more |
| Queries per hour at saturation, 1 TB | **2.7k** | 1.4k | **1.9×** more |
| Slowest 5% of queries with 64 users, 100 GB | **18 s** | 44 s | **2.4×** faster |

With 16 workers, Lakeserve reaches 75k queries per hour at 100 GB, and its slowest 5% finish in 4.6 s.

## Snowflake

These runs used a separate, smaller test: a dataset at scale factor 1 with a standard set of 11 queries and a heavy set of 8. Each figure is the total time for the set, measured with result reuse off on both engines.

| Lakeserve 4 workers ($3.87/h) vs Snowflake Large ($24/h) | Lakeserve | Snowflake | × |
|---|--:|--:|--:|
| Standard queries | **28.4 s** | 52.2 s | **1.8×** faster |
| Heavy queries | **98.0 s** | 145.8 s | **1.5×** faster |
| Standard, new parameters each run | **27.0 s** | 49.4 s | **1.8×** faster |
| Heavy, new parameters each run | **95.6 s** | 169.2 s | **1.8×** faster |

On bigger machines (4× m8gd.16xlarge against Snowflake 2XL), Lakeserve is 2.0× faster on standard queries and 1.2× faster on heavy ones.

## Correctness

Every answer from every engine is checked against DuckDB, run on the same data.

| Engine | 100 GB | 1 TB |
|---|--:|--:|
| Lakeserve | 507 / 515 match | 300 / 309 match |
| Databricks | 507 / 515 match | 299–300 / 309 match |
| ClickHouse | 403 / 515 match | 238 / 309 match, 9 queries fail |

The answers Lakeserve and Databricks get "wrong" are the same ones, and the two engines give identical answers on them. Queries q49 and q54 are read differently by DuckDB. On q65, and on q18 for Databricks, rows tie at the LIMIT cutoff, so either answer is valid.

> [!WARNING]
> One real bug: the current Lakeserve main returns wrong answers for q23b at 1 TB. It was introduced in lakeserve#364. Its timings are still counted in the tables above.

### Where Lakeserve still loses

- **Two union-heavy queries (q75, q05)** run their final step on the coordinator, so they don't get faster with more workers.
- **q78 uses about 5× the CPU** that ClickHouse needs for it.
- **Small queries such as q22 and q39** take about 1 s on Lakeserve and 0.2–0.3 s on ClickHouse.
- **Cold reads from S3** are slower than ClickHouse's reads from local disk.

## How it was measured

| | |
|---|---|
| **Data** | Generated with the official TPC-DS tools, written as Parquet and loaded into each engine the way that engine stores data: Lakeserve reads Iceberg on S3, ClickHouse uses its own tables on local NVMe, and Databricks uses managed Delta. |
| **Queries** | All 99 TPC-DS templates (103 queries), each generated with up to 5 parameter sets. Only the SQL dialect changes between engines. |
| **Warm** | The same queries repeated: 3 runs at 100 GB (median), 2 at 1 TB (mean). |
| **New parameters** | Four more parameter sets at 100 GB and two at 1 TB, each run once, so no query text repeats. |
| **Cold** | Every engine started with empty caches, then ran once. |
| **Fairness** | Result caches were off on every engine. One client in the same AWS zone timed every engine, except Databricks, which is timed by its own query history. |
| **Prices** | AWS on-demand prices for Lakeserve and ClickHouse, which assume the machines are always on. Databricks list price is $0.70 per DBU and is billed only while it runs. |

The written records in [`reports/`](reports/) hold the full detail: exact builds, per-query times and caveats. [`reports/README.md`](reports/README.md) indexes them.

## What's in this repo

```text
harness/      the benchmark runner, answer checker and analysis scripts
scripts/      cluster setup, data generation and the scripts each run used
queries/      every query each engine ran, by engine and parameter set
oracle/       DuckDB's reference answers (compressed)
runs/         raw per-query timings and logs for every run
reports/      one written record per run
```

<details>
<summary><strong>Rerunning a benchmark</strong></summary>

The runner reads `queries/` from next to itself:

```bash
cp harness/*.py . && mkdir -p res/duckdb_sp
tar --zstd -xf oracle/duckdb_sp-sf100.tar.zst -C res/duckdb_sp
python tpcds_bench.py lakeserve --sf 100 --seeds qual --passes 3 --phase warm --out runs/x.jsonl
python compare.py res duckdb_sp lakeserve 100
```

| Engine | Environment variables |
|---|---|
| Lakeserve | `LAKESERVE_URL`, `LAKESERVE_PASSWORD` |
| ClickHouse | `CLICKHOUSE_URL` |
| Databricks | `DATABRICKS_SERVER_HOSTNAME`, `DATABRICKS_HTTP_PATH`, and `DATABRICKS_CLIENT_ID` + `DATABRICKS_CLIENT_SECRET` or `DATABRICKS_TOKEN` |

The data is in `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/` (Parquet and Iceberg, us-west-2) and `s3://lakeserve-bench-289473115160-use2/tpcds-bench/` (Parquet and Delta, us-east-2). No secrets are committed.

</details>
