<p align="center">
  <img src="docs/assets/lakeserve-benchmarks-banner.svg" alt="Contrast Lakeserve Benchmarks" width="100%">
</p>

<h1 align="center">Contrast Lakeserve Benchmarks</h1>

<p align="center">
  Lakeserve against ClickHouse, Databricks SQL, Snowflake and DuckDB,<br>
  with every query, reference answer, raw run and written record.
</p>

<p align="center">
  <a href="#scoreboard">Scoreboard</a> ·
  <a href="#vs-clickhouse">ClickHouse</a> ·
  <a href="#vs-databricks">Databricks</a> ·
  <a href="#vs-snowflake">Snowflake</a> ·
  <a href="#vs-duckdb">DuckDB</a> ·
  <a href="#dashboard-race-every-engine">Dashboard race</a> ·
  <a href="#many-users-at-once">Many users</a> ·
  <a href="#correctness">Correctness</a> ·
  <a href="#where-lakeserve-loses">Where Lakeserve loses</a> ·
  <a href="#known-limitations">Limitations</a> ·
  <a href="#how-it-was-measured">Method</a>
</p>

<p align="center"><sub>Derived from TPC-DS. Not an audited TPC-DS result, and not comparable to one. See <a href="#known-limitations">Known limitations</a>.</sub></p>

---

## Scoreboard

The same three measures for every platform. TPC-DS rows show the 1 TB result first and the 100 GB result below it.

| Platform | Compared with | Typical query | Whole suite | Cost per run | Benchmarks run |
|---|---|--:|--:|--:|---|
| [**ClickHouse**, on the same Iceberg data in S3](#vs-clickhouse) | Lakeserve 4 workers ($3.92/h) vs one m8gd.16xlarge ($3.69/h) | **Lakeserve** 1.76× faster<br><sub>100 GB: 1.82×</sub> | **Lakeserve** 12× faster<br><sub>100 GB: 4.4×</sub> | **Lakeserve** 11× cheaper<br><sub>100 GB: 4.2×</sub> | TPC-DS 100 GB and 1 TB · dashboard race |
| [**ClickHouse**, on its own storage](#vs-clickhouse) | Same as above | **Lakeserve** 1.21× faster<br><sub>100 GB: 1.37×</sub> | **Lakeserve** 7.7× faster<br><sub>100 GB: 4.9×</sub> | **Lakeserve** 7.2× cheaper<br><sub>100 GB: 4.6×</sub> | TPC-DS 100 GB and 1 TB · many users |
| [**Databricks** SQL Serverless](#vs-databricks) | Lakeserve 16 workers ($15/h) vs Medium ($16.80/h) | **Lakeserve** 5.3× faster<br><sub>100 GB: 8.2×</sub> | **Lakeserve** 3.7× faster<br><sub>100 GB: 6.1×</sub> | **Lakeserve** 4.1× cheaper<br><sub>100 GB: 6.9×</sub> | TPC-DS 100 GB and 1 TB on Medium, Large and X-Large · dashboard race |
| [**Snowflake**](#vs-snowflake) | Lakeserve 4 workers ($3.87/h) vs Large ($24/h), about the same hardware | **Lakeserve** 2.0× faster | **Lakeserve** 2.1× faster | **Lakeserve** 13× cheaper | Snowflake comparison suite, heavy set only; Lakeserve here is main as of 2026-11-28, before three later speedups |
| [**DuckDB**, on the same Iceberg data in S3](#vs-duckdb) | Lakeserve 4 workers ($3.92/h) vs one m8gd.16xlarge ($3.69/h) | **Lakeserve** 1.35× faster<br><sub>100 GB: 1.06×</sub> | **Lakeserve** 1.28× faster<br><sub>100 GB: DuckDB 1.17×</sub> | **Lakeserve** 1.20× cheaper<br><sub>100 GB: DuckDB 1.24×</sub> | TPC-DS 100 GB and 1 TB · many users · Snowflake comparison suite · dashboard race |
| [**DuckDB**, on its own storage](#vs-duckdb) | Same as above | **DuckDB** 2.6× faster<br><sub>100 GB: 2.5×</sub> | **DuckDB** 1.86× faster<br><sub>100 GB: 2.27×</sub> | **DuckDB** 1.98× cheaper<br><sub>100 GB: 2.4×</sub> | TPC-DS 100 GB and 1 TB · many users |

**DuckDB on its own storage beats Lakeserve on every measure at the same price.** It is 2.6× faster on a typical TPC-DS query at 1 TB and 2.5× faster at 100 GB, and it served 2.6× as many queries per hour when many users shared it (measured on 2026-11-29). Lakeserve wins against every other platform here, and against DuckDB when both read the same Iceberg data at 1 TB. These wins depend on three changes merged on 2026-11-30. Before them, ClickHouse on its own storage was 1.11× faster than Lakeserve on a typical 1 TB query ([details](#current-main)). The [DuckDB section](#vs-duckdb) and [Where Lakeserve loses](#where-lakeserve-loses) give the detail.

**How to read the numbers:**
- **×** compares Lakeserve with one other platform. "Lakeserve 1.5× faster" means Lakeserve took a third less time. "DuckDB 2.6× faster" means Lakeserve took 2.6 times as long.
- In the tables, the number in brackets after another engine's result is how many times faster or cheaper Lakeserve is. Where Lakeserve loses, the bracket says "slower", "fewer" or "more" (for cost). The best result in each column or row is in bold.
- **Typical query** is the geometric mean of the per-query times over the 94 TPC-DS queries that every engine answers. ClickHouse can't run 9 of the 103 queries. The geometric mean stops one very slow query from deciding the result.
- **Whole suite** is the total time to run those 94 queries once.
- **Cost per run** is the whole-suite time multiplied by the hourly price.
- **Matched price:** Lakeserve on 4 workers ($3.92/h) is compared with ClickHouse and DuckDB on one m8gd.16xlarge ($3.69/h). Lakeserve on 16 workers ($15/h) is compared with Databricks Medium ($16.80/h). Snowflake Large runs on about the same hardware as Lakeserve's 4 workers.
- Times are warm (data read once before, caches full) unless a column says cold. No engine was allowed to return a stored result.
- **Whole-suite ratios against ClickHouse come mostly from a few queries** that take ClickHouse 8–26 minutes each. Without its 3 slowest queries, Lakeserve's lead on the 1 TB suite drops from 7.7× to 1.33× against ClickHouse on its own storage ([details](#vs-clickhouse)). The typical-query figure is the fairer single number.

<details>
<summary><b>Is 5 machines against 1 a fair match?</b></summary>

At matched price the hardware is almost the same. Spot machines ran where possible, but every price here is the on-demand list price.

| | vCPUs | Memory | Local NVMe | Network | $/h |
|---|--:|--:|--:|---|--:|
| Lakeserve: 1 m8gd.xlarge coordinator + 4 m8gd.4xlarge workers | 68 | 272 GiB | 4,037 GB | up to 15 Gbit/s per worker | 3.92 |
| ClickHouse or DuckDB: 1 m8gd.16xlarge | 64 | 256 GiB | 3,800 GB | 30 Gbit/s | 3.69 |

Lakeserve gets 4 more vCPUs and 16 GiB more memory, all on the coordinator, for 6% more per hour. Its workers together can burst to more network bandwidth, which can help when reading from S3. In exchange, Lakeserve has to move data between machines, which a single machine never does. Lakeserve on 16 workers ($15/h) against one m8gd.48xlarge ($11.07/h) is a looser match, shown in the DuckDB section for reference.

</details>

> [!NOTE]
> Lakeserve's 4-worker TPC-DS numbers are Lakeserve main as of 2026-11-30. That includes three changes merged on 2026-11-30: lakeserve#367 (moves the build side of some joins from the coordinator onto the workers), lakeserve#368 (runs union queries on the workers) and datafusion#126 (fixes a slow step in grouped aggregation). It also includes two later changes: lakeserve#370 (checking whether a table changed no longer holds up a query) and datafusion#127 (a cheaper filter for lists of integer values in scans). Two smaller DataFusion changes from the same day (datafusion#103 and #119) are in it too. Before the three changes, main was 1.34× slower on a typical 1 TB query and took 2.0× as long for the whole 1 TB suite, on 4 workers. At 100 GB it was 1.18× slower on a typical query and took 1.43× as long for the suite.
>
> **Not rerun:** the 8- and 16-worker TPC-DS rows, many users and the dashboard race were measured on 2026-11-29, with the three changes but before lakeserve#370 and datafusion#127. The Snowflake comparison ran on main as of 2026-11-28, before all of these changes.

<a id="current-main"></a>

<details>
<summary><b>What these comparisons looked like before the three changes</b></summary>

Lakeserve main as of 2026-11-28, before the three changes, on 4 workers, measured on the same machines with the same protocol. Each bracket compares the row with that earlier main. The first row is the measurement of 2026-11-29, with the three changes but before lakeserve#370 and datafusion#127; main as of 2026-11-30 is in the tables below.

| Engine, warm | 100 GB typical | 100 GB suite | 1 TB typical | 1 TB suite |
|---|--:|--:|--:|--:|
| Lakeserve main now, with the three changes | 0.253 s | 43.9 s | 1.84 s | 385 s |
| **Lakeserve main before the changes** | 0.289 s | 63.1 s | 2.44 s | 825 s |
| ClickHouse on its own storage | 0.338 s (main 1.17× faster) | 216 s (main 3.4× faster) | **2.18 s (ClickHouse 1.11× faster)** | 3,144 s (main 3.8× faster) |
| ClickHouse on the same Iceberg data | 0.448 s (main 1.55× faster) | 195 s (main 3.1× faster) | 3.19 s (main 1.31× faster) | 4,845 s (main 5.9× faster) |
| DuckDB on its own storage | 0.098 s (DuckDB 2.9× faster) | 19.5 s (DuckDB 3.2× faster) | 0.703 s (DuckDB 3.5× faster) | 220 s (DuckDB 3.8× faster) |
| DuckDB on the same Iceberg data | 0.260 s (DuckDB 1.11× faster) | 37.8 s (DuckDB 1.67× faster) | 2.45 s (level) | 522 s (DuckDB 1.58× faster) |

Before the changes, ClickHouse on its own storage won a typical 1 TB query, and DuckDB on Iceberg won at 100 GB and on the 1 TB suite. The earlier main was not run on 16 workers, so there is no before-and-after comparison with Databricks.

</details>

---

## vs ClickHouse

ClickHouse 26.11.5.8 ran on one m8gd.16xlarge (64 vCPUs, $3.69/h) in two ways:
- **On its own storage:** MergeTree tables on the machine's local NVMe disks.
- **On the same Iceberg data in S3:** reading Lakeserve's Iceberg tables, with a 2,000 GiB cache on local NVMe.

Every benchmark run against ClickHouse:

| Benchmark | How ClickHouse read the data | Machines | Lakeserve result |
|---|---|---|---|
| TPC-DS 1 TB | Same Iceberg tables in S3 | Lakeserve 4 workers ($3.92/h) vs one m8gd.16xlarge ($3.69/h) | **1.76×** faster typical, **12×** faster suite, **11×** cheaper |
| TPC-DS 100 GB | Same Iceberg tables in S3 | Same as above | **1.82×** faster typical, **4.4×** faster suite, **4.2×** cheaper |
| TPC-DS 1 TB | Its own MergeTree tables on local NVMe | Same as above | **1.21×** faster typical, **7.7×** faster suite, **7.2×** cheaper |
| TPC-DS 100 GB | Its own MergeTree tables on local NVMe | Same as above | **1.37×** faster typical, **4.9×** faster suite, **4.6×** cheaper |
| Many dashboard users, 100 GB and 1 TB (2026-11-29) | Its own MergeTree tables on local NVMe | Same as above | **1.82–1.86×** more queries per hour |
| Dashboard queries, 100M events (2026-11-29) | Same Iceberg table in S3 | One 4-vCPU machine each, $0.23/h | **2.71×** faster typical, **2.33×** faster total |

On the same Iceberg data, Lakeserve wins every measure, both cold protocols included. On its own storage, ClickHouse is close on a typical query (1.13–1.37× behind Lakeserve), but a few very slow queries make its whole suite 4.9–7.7× longer.

<details>
<summary><b>Is the whole-suite gap just a few slow queries?</b> Mostly, yes.</summary>

A handful of queries take ClickHouse 8–26 minutes each, and they decide most of its whole-suite time. This table leaves out the queries ClickHouse finds slowest. Each figure is how many times longer ClickHouse takes than Lakeserve (4 workers) on the queries that remain.

| Whole suite | All 94 | Without its 3 slowest | Without its 5 slowest | Without its 10 slowest |
|---|--:|--:|--:|--:|
| 1 TB, ClickHouse on its own storage | 7.7× | 1.33× | 1.40× | 1.30× |
| 1 TB, ClickHouse on the same Iceberg data | 12× | 5.2× | 3.5× | 1.13× |
| 100 GB, ClickHouse on its own storage | 4.9× | 1.26× | 1.32× | 1.29× |
| 100 GB, ClickHouse on the same Iceberg data | 4.4× | 1.62× | 1.48× | 1.55× |

The 3 slowest are q14b, q95 and q67 on its own storage, and q14b, q50 and q93 on Iceberg at 1 TB. On the median query, ClickHouse takes 1.19–1.77× as long as Lakeserve. For a single comparison with ClickHouse, use the typical query rather than the whole suite.

</details>

<details>
<summary><b>How ClickHouse was set up, and what we didn't tune</b></summary>

- ClickHouse 26.11.5.8, the latest stable release, with the result cache off (`use_query_cache=0`).
- Session settings that make ClickHouse follow standard SQL, so TPC-DS answers come out right: `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1` and `prefer_column_name_to_alias=1`. `max_memory_usage=0` removes the per-query memory limit.
- MergeTree tables are sorted by each table's TPC-DS primary key. On Iceberg, ClickHouse has a 2,000 GiB cache on local NVMe.
- The queries are the generated TPC-DS text with dialect changes only. We didn't rewrite any query for ClickHouse, and we didn't try other join algorithms or per-query settings. ClickHouse experts could probably speed up the slowest queries, such as q95 and q14b, with different join settings. We haven't measured that.
- The 9 queries ClickHouse can't run (q14a, q33, q47, q56, q57, q58, q60, q71 and q75) fail with analyzer errors. We didn't rewrite them, and every comparison leaves them out.
- This release reproduced the earlier published ClickHouse numbers within ±5%.

</details>

### ClickHouse: TPC-DS 1 TB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | **1.81 s** | **410 s** | **1.89 s** | **1.90 s** | **2.16 s** | **$0.45** |
| ClickHouse on its own storage | 3.69 | 2.18 s (1.21×) | 3,144 s (7.7×) | 2.17 s (1.15×) | 2.14 s (1.13×) | – | $3.22 (7.2×) |
| ClickHouse on the same Iceberg data in S3 | 3.69 | 3.19 s (1.76×) | 4,845 s (12×) | 3.37 s (1.78×) | 3.14 s (1.66×) | 3.51 s (1.62×) | $4.97 (11×) |

### ClickHouse: TPC-DS 100 GB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | **0.246 s** | **44.2 s** | **0.259 s** | **0.307 s** | **0.407 s** | **$0.048** |
| ClickHouse on its own storage | 3.69 | 0.338 s (1.37×) | 216 s (4.9×) | 0.344 s (1.33×) | 0.345 s (1.13×) | – | $0.22 (4.6×) |
| ClickHouse on the same Iceberg data in S3 | 3.69 | 0.448 s (1.82×) | 195 s (4.4×) | 0.477 s (1.85×) | 0.508 s (1.65×) | 0.642 s (1.58×) | $0.20 (4.2×) |

Each × compares the row with Lakeserve on 4 workers. Compare engines only within one cold column. ClickHouse on its own storage has no "first read from S3" column, because its data always lives on local disk. Reading everything from S3 for the first time adds 14–33% to Lakeserve's typical query on 4 workers, compared with a cold start over local disk.

### Biggest differences at 1 TB

| Query | Lakeserve, 4 workers | ClickHouse on its own storage | ClickHouse on the same Iceberg data |
|---|--:|--:|--:|
| q95 | **1.5 s** | 686 s (464×) | 400 s (271×) |
| q14b | **29 s** | 1,554 s (53×) | 1,123 s (38×) |
| q50 | **2.6 s** | 6.1 s (2.4×) | 1,017 s (394×) |
| q93 | 7.2 s | **4.3 s** (1.67× slower) | 787 s (109×) |
| q72 | **2.4 s** | 29 s (12×) | 63 s (26×) |
| q67 | **58 s** | 479 s (8.3×) | 433 s (7.5×) |
| q78 | **16.2 s** | 21.9 s (1.35×) | 20.0 s (1.24×) |

q78 used to be a clear ClickHouse win (140 s on Lakeserve against about 21 s). datafusion#126 fixed the slow step behind it.

### Where ClickHouse wins

- **Small filtered scans of one fact table.** ClickHouse on its own storage is faster on 30 of the 94 queries at 1 TB and 28 at 100 GB. The largest gaps at 1 TB are q03 (0.07 s against 0.73 s, 11×), q55 (8.8×), q92 (8.5×), q37 (7.2×), q82 (6.5×), q19 (5.5×) and q42 (4.7×). Lakeserve takes 0.6–2.3 s on these and ClickHouse 0.07–0.42 s. The gap is as large when both start cold from local disk, so it is not about where the data is stored.
- **q64 and q22 at 1 TB:** 0.84 s against 5.4 s, and 0.64 s against 2.9 s.
- **On the same Iceberg data,** ClickHouse is faster on 33 of 94 queries at 1 TB, by up to 4.0× (q22), and by 1.9–2.3× on q39b, q16 and q39a.
- **Failing queries:** ClickHouse can't run 9 of the 103 queries at all (q14a, q33, q47, q56, q57, q58, q60, q71, q75). Every comparison uses the 94 that every engine answered.

---

## vs Databricks

Databricks SQL Serverless (Photon, dbsql 2026.46) read its own managed Delta copy of the same data. Every benchmark run against Databricks:

| Benchmark | Matchup | Lakeserve result |
|---|---|---|
| TPC-DS 100 GB, same price | Lakeserve 16 workers ($15/h) vs Medium ($16.80/h) | **8.2×** faster typical, **6.1×** faster suite, **6.9×** cheaper |
| TPC-DS 100 GB vs the biggest size | Lakeserve 16 workers ($15/h) vs X-Large ($56/h) | **7.5×** faster typical, **5.6×** faster suite, **21×** cheaper |
| TPC-DS 1 TB, same price | Lakeserve 16 workers ($15/h) vs Medium ($16.80/h) | **5.3×** faster typical, **3.7×** faster suite, **4.1×** cheaper |
| TPC-DS 1 TB vs the biggest size | Lakeserve 16 workers ($15/h) vs X-Large ($56/h) | **3.2×** faster typical, **2.0×** faster suite, **7.4×** cheaper |
| Dashboard queries, 100M events | Lakeserve on one 4-vCPU machine ($0.23/h) vs Small ($8.40/h) | **6.3×** faster typical, **3.8×** faster total |

### Databricks: TPC-DS 1 TB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | 1.81 s | 410 s | 1.89 s | 2.16 s | $0.45 |
| Lakeserve, 8 workers (2026-11-29) | 7.61 | 1.07 s | 207 s | 1.11 s | 1.24 s | **$0.44** |
| Lakeserve, 16 workers (2026-11-29) | 15.00 | **0.643 s** | **123 s** | **0.676 s** | **0.856 s** | $0.51 |
| Databricks Medium | 16.80 | 3.43 s (5.3×) | 450 s (3.7×) | 3.49 s (5.2×) | 4.09 s (4.8×) | $2.10 (4.1×) |
| Databricks Large | 28.00 | 2.44 s (3.8×) | 303 s (2.5×) | 2.44 s (3.6×) | 3.21 s (3.8×) | $2.36 (4.6×) |
| Databricks X-Large | 56.00 | 2.04 s (3.2×) | 243 s (2.0×) | 2.01 s (3.0×) | 2.76 s (3.2×) | $3.78 (7.4×) |

### Databricks: TPC-DS 100 GB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | 0.246 s | 44.2 s | 0.259 s | 0.407 s | **$0.048** |
| Lakeserve, 8 workers (2026-11-29) | 7.61 | 0.183 s | 29.1 s | 0.196 s | 0.309 s | $0.061 |
| Lakeserve, 16 workers (2026-11-29) | 15.00 | **0.150 s** | **22.3 s** | **0.161 s** | **0.265 s** | $0.093 |
| Databricks Medium | 16.80 | 1.22 s (8.2×) | 137 s (6.1×) | 1.19 s (7.4×) | 1.65 s (6.2×) | $0.64 (6.9×) |
| Databricks Large | 28.00 | 1.19 s (8.0×) | 133 s (6.0×) | 1.12 s (6.9×) | 1.59 s (6.0×) | $1.03 (11×) |
| Databricks X-Large | 56.00 | 1.13 s (7.5×) | 124 s (5.6×) | 1.08 s (6.7×) | 1.59 s (6.0×) | $1.93 (21×) |

Each × compares the row with Lakeserve on 16 workers, the closest in price to Databricks Medium. The 8- and 16-worker rows were measured on 2026-11-29, before lakeserve#370 and datafusion#127; the 4-worker rows are main as of 2026-11-30. At 100 GB, a bigger Databricks warehouse barely helps: X-Large costs 3.3× more per hour than Medium and is 1.09× faster.

Databricks has only one cold column. Stopping a warehouse releases its compute and its local disk cache, so every cold start reads from S3. There is no way to restart it with data still on local disk.

### Where Databricks wins

- **Large and X-Large finish the 1 TB suite sooner than Lakeserve on 4 workers:** 303 s and 243 s against 410 s. They cost 7–14× more per hour, so each run still costs 5.3–8.5× more than on Lakeserve.
- **A few 1 TB queries against 16 workers (2026-11-29):** X-Large is faster on 4 of the 94 (q09, q14b, q23a and q23b), and Large on 1 (q23a). At 100 GB, no Databricks size is faster than Lakeserve on 16 workers on any of the 94 queries.

> [!NOTE]
> Databricks times come from its own query history, so they leave out the network trip to the client. The other engines are timed by a client in the same AWS zone. Databricks reads managed Delta in us-east-2; the other engines read data in us-west-2. Prices are list prices ($0.70 per DBU), billed only while a warehouse runs. Lakeserve, ClickHouse and DuckDB are priced as machines that are always on.

---

## vs Snowflake

This is a separate test from TPC-DS: the Snowflake comparison suite at scale factor 1, run over our own security dataset (CVEs, scanners, exposure history). It has a standard set of 11 queries and a heavy set of 8. Each figure is the total time for the set: for each query, the median of 5 timed rounds after one first round. Snowflake reads its own native tables and Lakeserve reads Iceberg in S3. Result reuse is off on both engines. Snowflake was not part of the TPC-DS runs or the dashboard race.

Snowflake doesn't publish warehouse hardware. 2X-Large is usually put at 256 vCPUs (32 nodes of 8), and Large has a quarter of its nodes, so about 64 vCPUs. That is the same as Lakeserve's 4 workers, and Snowflake charges about 6× more per hour for it ($24/h at $3 per credit, against $3.87/h).

<details>
<summary><b>How sure is the hardware match?</b></summary>

Not very. Snowflake doesn't publish what a warehouse runs on, and the 256-vCPU figure for 2X-Large is an outside estimate, not a Snowflake number. Treat "about the same hardware" as approximate. The speed and cost figures don't depend on it, because they compare each service's hourly price and how long it took.

Two other things to know:
- Snowflake reads its own native tables, loaded from the same data, while Lakeserve reads Iceberg in S3. That favours Snowflake.
- We wrote this suite: our queries over our own security dataset. It isn't a standard benchmark.

</details>

> [!NOTE]
> **Snowflake was not rerun in full.** On 2026-11-28 the account's credit limit stopped Snowflake after 3 of the 5 timed rounds of the heavy set. So only that set ran side by side, and Snowflake's medians are over 3 rounds. We chose not to rerun it. The Lakeserve numbers in this section come from main as of 2026-11-28, before the three changes merged on 2026-11-30.

### Lakeserve (2026-11-28) vs Snowflake Large, heavy set

Rerun on 2026-11-28, both engines side by side. The earlier Lakeserve column is the version from 2026-11-25, for reference.

| Heavy query, same text each run | Earlier Lakeserve (2026-11-25) | Lakeserve (2026-11-28) | Snowflake Large | × |
|---|--:|--:|--:|--:|
| h01 exposure history | 11.97 s | **6.71 s** | 10.77 s | **1.60×** faster |
| h02 remediation age | 14.65 s | **5.37 s** | 12.37 s | **2.31×** faster |
| h03 top CVEs per team | 7.69 s | **6.82 s** | 12.07 s | **1.77×** faster |
| h04 weekly churn | 19.84 s | **17.72 s** | 25.66 s | **1.45×** faster |
| h05 file path search | 5.75 s | **5.32 s** | 10.48 s | **1.97×** faster |
| h06 account exposure | 18.72 s | **15.29 s** | 35.00 s | **2.29×** faster |
| h07 cube over two weeks | 15.17 s | **10.08 s** | 34.88 s | **3.46×** faster |
| h08 scanner overlap | 4.26 s | **3.75 s** | 7.10 s | **1.89×** faster |
| **Typical query** | | | | **2.0×** faster |
| **All 8 heavy queries** | 98.0 s | **71.1 s** | 148.3 s | **2.1×** faster |
| **Cost per run** | $0.11 | **$0.076** | $0.99 | **13×** cheaper |

Snowflake's times this run are within 1–5% of its earlier ones per query. Snowflake's medians are over its 3 completed rounds.

On its own, the 2026-11-28 Lakeserve also improved on the other sets (Snowflake could not run them):
- **Standard queries:** 24.1 s, down from 28.4 s.
- **Standard queries, new parameters each run:** 23.9 s, down from 27.0 s.
- **Heavy queries, new parameters each run:** 84.8 s, down from 95.6 s.
- **New parameter sets never run before:** 23.2 s (standard) and 69.9 s (heavy). These have no Snowflake answers to check against yet.

### Earlier Lakeserve version vs Snowflake (2026-11-25)

The last full comparison, on an earlier Lakeserve version. It has not been rerun.

| Lakeserve 4 workers ($3.87/h) vs Snowflake Large ($24/h) | Lakeserve | Snowflake | Faster | Cost per run | Cheaper |
|---|--:|--:|--:|--:|--:|
| Standard queries | **28.4 s** | 52.2 s | **1.8×** | **$0.030** vs $0.35 | **11×** |
| Heavy queries | **98.0 s** | 145.8 s | **1.5×** | **$0.11** vs $0.97 | **9.2×** |
| Standard, new parameters each run | **27.0 s** | 49.4 s | **1.8×** | **$0.029** vs $0.33 | **11×** |
| Heavy, new parameters each run | **95.6 s** | 169.2 s | **1.8×** | **$0.10** vs $1.13 | **11×** |

| Lakeserve 4× m8gd.16xlarge ($15/h) vs Snowflake 2X-Large ($96/h) | Lakeserve | Snowflake | Faster | Cost per run | Cheaper |
|---|--:|--:|--:|--:|--:|
| Standard queries | **10.2 s** | 20.4 s | **2.0×** | **$0.043** vs $0.54 | **13×** |
| Heavy queries | **33.1 s** | 39.7 s | **1.2×** | **$0.14** vs $1.06 | **7.7×** |
| Standard, new parameters each run | **10.3 s** | 19.2 s | **1.9×** | **$0.043** vs $0.51 | **12×** |
| Heavy, new parameters each run | **32.7 s** | 48.2 s | **1.5×** | **$0.14** vs $1.29 | **9.4×** |

### Where Snowflake wins

- **h01 and h02 on the earlier version:** Snowflake Large won both (10.63 s against 11.97 s, and 12.45 s against 14.65 s), and 2X-Large won h01 (4.04 s against 6.09 s). The join's runtime filter was being thrown away, so h01 moved 31 GB of rows per worker between machines. Main since 2026-11-28 keeps the filter, h01 moves 6 GB, and Lakeserve now wins both against Large. 2X-Large hasn't been rerun.
- **One small query on the earlier version:** with new parameters each run, 2X-Large answers q01 in 0.36 s against 0.48 s.
- **h04 got slower on Lakeserve:** 17.72 s now against 14.72 s on a version between the two shown here. It still beats Snowflake Large, and the cause is not known yet.

There are no very slow outlier queries in this suite, as there are against ClickHouse in TPC-DS, so the totals stay close to the typical per-query margin.

---

## vs DuckDB

DuckDB 2.0.1 ran on the same machine and price as ClickHouse: one m8gd.16xlarge (64 vCPUs, $3.69/h), with 64 threads and a 200 GiB memory limit. It ran in two ways:
- **On its own storage:** a native DuckDB file on the machine's local NVMe disks, loaded from the same Parquet files as ClickHouse, with no sort order or indexes.
- **On the same Iceberg data in S3:** reading Lakeserve's Iceberg tables, with Iceberg metadata reused for up to 60 s (as for ClickHouse). DuckDB keeps S3 data in a cache in memory.

**On its own storage, DuckDB is the fastest engine in these benchmarks at this price.** On the same Iceberg data, Lakeserve is faster at 1 TB. At 100 GB it is slightly faster on a typical query, but DuckDB finishes the whole suite sooner.

Every benchmark run against DuckDB:

| Benchmark | How DuckDB read the data | Machines | Result |
|---|---|---|---|
| TPC-DS 1 TB | Its own file on local NVMe | Lakeserve 4 workers ($3.92/h) vs one m8gd.16xlarge ($3.69/h) | **DuckDB** 2.6× faster typical, 1.86× faster suite, 1.98× cheaper |
| TPC-DS 100 GB | Its own file on local NVMe | Same as above | **DuckDB** 2.5× faster typical, 2.27× faster suite, 2.4× cheaper |
| TPC-DS 1 TB | Same Iceberg tables in S3 | Same as above | **Lakeserve** 1.35× faster typical, 1.28× faster suite, 1.20× cheaper |
| TPC-DS 100 GB | Same Iceberg tables in S3 | Same as above | **Lakeserve** 1.06× faster typical; **DuckDB** 1.17× faster suite and 1.24× cheaper |
| TPC-DS 1 TB, bigger machine | Its own file on local NVMe | Lakeserve 16 workers ($15/h, 2026-11-29) vs one m8gd.48xlarge ($11.07/h) | **DuckDB** 1.18× faster typical and 1.32× cheaper; **Lakeserve** 1.03× faster suite |
| TPC-DS 1 TB, bigger machine | Same Iceberg tables in S3 | Same as above | **Lakeserve** 1.91× faster typical, 1.65× faster suite, 1.22× cheaper |
| Many dashboard users, 100 GB and 1 TB (2026-11-29) | Its own file on local NVMe | Lakeserve 4 workers vs one m8gd.16xlarge | **DuckDB** 2.6× more queries per hour |
| Many dashboard users, 100 GB (2026-11-29) | Same Iceberg tables in S3 | Same as above | **Lakeserve** 1.03× more queries per hour |
| Snowflake comparison suite | Same Iceberg tables in S3 | Lakeserve 4 workers ($3.87/h) vs one m8gd.16xlarge | **Lakeserve** 1.2–3.6× faster on every set |
| Dashboard queries, 100M events (2026-11-29) | Same Iceberg table in S3 | One 4-vCPU machine each, $0.23/h | **Lakeserve** 2.65× faster typical, 1.84× faster total |

### DuckDB: TPC-DS 1 TB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | 1.81 s | 410 s | 1.89 s | 1.90 s | **2.16 s** | $0.45 |
| DuckDB on its own storage | 3.69 | **0.703 s** (2.6× slower) | **220 s** (1.86× slower) | **0.734 s** (2.6× slower) | **0.742 s** (2.6× slower) | – | **$0.23** (1.98× more) |
| DuckDB on the same Iceberg data in S3 | 3.69 | 2.45 s (1.35×) | 522 s (1.28×) | 2.64 s (1.40×) | – | 2.72 s (1.26×) | $0.54 (1.20×) |
| DuckDB on Iceberg, cache spilled to NVMe | 3.69 | 2.00 s (1.10×) | 435 s (1.06×) | 2.04 s (1.08×) | – | 2.50 s (1.16×) | $0.45 (level) |

### DuckDB: TPC-DS 100 GB

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve, 4 workers | 3.92 | 0.246 s | 44.2 s | 0.259 s | 0.307 s | 0.407 s | $0.048 |
| DuckDB on its own storage | 3.69 | **0.098 s** (2.5× slower) | **19.5 s** (2.27× slower) | **0.099 s** (2.6× slower) | **0.113 s** (2.7× slower) | – | **$0.020** (2.4× more) |
| DuckDB on the same Iceberg data in S3 | 3.69 | 0.260 s (1.06×) | 37.8 s (1.17× slower) | 0.285 s (1.10×) | – | **0.381 s** (1.07× slower) | $0.039 (1.24× more) |

How to read these tables:
- **DuckDB on its own storage is faster than Lakeserve on 98 of the 103 queries at 1 TB and 97 at 100 GB.** At 1 TB, Lakeserve wins only q02, q51, q68, q72 and q78.
- **DuckDB on Iceberg has no "cold, data on local disk" column.** It keeps S3 data only in memory, so every new DuckDB process reads S3 again. Lakeserve and ClickHouse keep their local caches across a restart.
- **At 1 TB, DuckDB on Iceberg is limited by memory.** The 254 GB of Iceberg data doesn't fit in its 200 GiB memory limit, so every warm pass read about 245–250 GB from S3 again. Letting DuckDB spill its cache to the local NVMe disk (a setting that is off by default) cuts that to about 2 GB and brings it within 1.10× of Lakeserve. With DuckDB's shipped defaults, which re-read Iceberg metadata on every query, it is 1.56× behind Lakeserve at 1 TB and 2.6× behind at 100 GB.

### DuckDB on a bigger machine, TPC-DS 1 TB

The closest single machine to Lakeserve on 16 workers ($15/h) is one m8gd.48xlarge (192 vCPUs, $11.07/h). The Lakeserve row was measured on 2026-11-29, before lakeserve#370 and datafusion#127.

| Engine | $/h | Typical query | Whole suite | New parameters each run | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| Lakeserve, 16 workers | 15.00 | 0.643 s | **123 s** | 0.676 s | 0.710 s | **0.856 s** | $0.51 |
| DuckDB on its own storage | 11.07 | **0.544 s** (1.18× slower) | 127 s (1.03×) | **0.535 s** (1.26× slower) | **0.677 s** (1.05× slower) | – | **$0.39** (1.32× more) |
| DuckDB on the same Iceberg data in S3 | 11.07 | 1.23 s (1.91×) | 203 s (1.65×) | 1.30 s (1.92×) | – | 1.79 s (2.09×) | $0.62 (1.22×) |

### DuckDB: Snowflake comparison suite

DuckDB on the same Iceberg data, against the Lakeserve and Snowflake Large runs of 2026-11-28 (main as of 2026-11-28, before the three changes).

| Set | Lakeserve, 4 workers ($3.87/h) | DuckDB on Iceberg ($3.69/h) | Snowflake Large ($24/h) |
|---|--:|--:|--:|
| Heavy queries | **71.1 s** | 258.2 s (3.6×) | 148.3 s (2.1×) |
| Standard queries | **24.1 s** | 40.1 s (1.66×) | not run |
| Heavy, new parameters each run | **84.8 s** | 178.9 s (2.1×) | not run |
| Standard, new parameters each run | **23.9 s** | 36.6 s (1.53×) | not run |
| Heavy, parameter sets never run before | **69.9 s** | 110.5 s (1.58×) | not run |
| Standard, parameter sets never run before | **23.2 s** | 28.2 s (1.22×) | not run |

One query, h06, takes DuckDB 175 s of its 258 s. Without it, DuckDB's heavy total is 83.4 s against Snowflake's 113.3 s. DuckDB is faster than Lakeserve on h04 (9.6 s against 17.7 s) and on four of the standard queries (q02 to q05).

> [!NOTE]
> Things to know about the DuckDB numbers:
> - DuckDB runs inside the benchmark program, so its times include no network trip. The other engines were timed from a separate client machine. The answers are small, so this helps DuckDB only a little.
> - DuckDB is one process on one machine. It has no failover and can't grow past one machine. With 64 users at 1 TB it reached its memory limit: nothing failed, but 1% of queries took longer than 86 s.
> - DuckDB's own tables were loaded with no sort order. ClickHouse's MergeTree tables are sorted, because MergeTree requires a sort key.

DuckDB also produced the reference answers for every correctness check, using its own copy of the Parquet data.

---

<a id="the-iceberg-race-every-engine"></a>

## Dashboard race, every engine

Ten dashboard questions over 100M product events and 553k users, recorded on 2026-11-29, before lakeserve#370 and datafusion#127. Lakeserve, ClickHouse and DuckDB each ran alone on their own identical machine: one m8gd.xlarge (4 vCPUs, local NVMe, $0.23/h) in us-east-1, next to the data. All three read the same Iceberg tables in S3. Databricks Serverless Small ($8.40/h) read its own loaded Delta copy with the same rows. Result caches and result reuse were off on every engine, and ClickHouse had a 150 GiB local NVMe cache. Each warm figure is the median of 5 rounds after one warm-up round.

This race replaces the one published on 2026-11-20 (Lakeserve 8.4× faster than ClickHouse), which let Lakeserve reuse whole results and gave ClickHouse no local cache.

| Question | Lakeserve | ClickHouse on Iceberg | DuckDB on Iceberg | Databricks Small |
|---|--:|--:|--:|--:|
| 2025 attrition by department | **37 ms** | 162 ms (4.4×) | 216 ms (5.9×) | 874 ms (24×) |
| Ads cohort of one week | **144 ms** | 565 ms (3.9×) | 499 ms (3.5×) | 1,123 ms (7.8×) |
| One week of tool errors | **66 ms** | 232 ms (3.5×) | 298 ms (4.5×) | 927 ms (14×) |
| Time off by location | **62 ms** | 220 ms (3.5×) | 285 ms (4.6×) | 924 ms (15×) |
| Model spend | **503 ms** | 1,552 ms (3.1×) | 676 ms (1.34×) | 897 ms (1.78×) |
| Agent spend by plan | **601 ms** | 1,737 ms (2.9×) | 830 ms (1.38×) | 965 ms (1.61×) |
| Engagement by department and year | **76 ms** | 212 ms (2.8×) | 240 ms (3.2×) | 849 ms (11×) |
| Revenue by campaign | **162 ms** | 352 ms (2.2×) | 331 ms (2.0×) | 1,110 ms (6.8×) |
| Team seats by country | **142 ms** | 236 ms (1.66×) | 361 ms (2.5×) | 938 ms (6.6×) |
| Events by type | **891 ms** | 997 ms (1.12×) | 1,196 ms (1.34×) | 1,532 ms (1.72×) |
| **Typical question** | | **2.71×** | **2.65×** | **6.3×** |
| **All ten** | **2.69 s** | 6.26 s (2.33×) | 4.93 s (1.84×) | 10.14 s (3.8×) |
| **Typical question, new parameters each run** | | **3.27×** | **3.49×** | **7.2×** |
| **Typical question, cold, data on local disk** | | **1.44×** | – | – |
| **Typical question, cold, first read from S3** | | **2.58×** | 1.05× | – |

How to read the race:
- **Cold, data on local disk:** each engine restarted, with its local NVMe cache kept. ClickHouse wins one question here (team seats by country, 347 ms against 380 ms). DuckDB has no local copy of S3 data, so a restarted DuckDB reads S3 and belongs only in the next row.
- **Cold, first read from S3:** local caches wiped too. DuckDB is level with Lakeserve (1.05× on a typical question, 1.02× in total) and wins 4 of the 10 questions.
- **Databricks** has no cold rows. Its first-read-from-S3 run broke off when its login token expired and was not rerun. Its times include about 0.25 s per query of API polling. Measured by its own query history instead, its warm total is 7.57 s, 2.8× Lakeserve's.
- **Snowflake** didn't run this race.

Every engine returned the same answers: 370 answer pairs checked, 0 mismatches.

---

## Many users at once

Measured on 2026-11-29, before lakeserve#370 and datafusion#127. Simulated BI users each run a mix of 21 TPC-DS report queries (5 parameter sets each) back to back. Each level ran for 300 s after 60 s of warm-up. "At saturation" is the highest throughput over the levels tried: 1, 16, 32 and 64 users at 100 GB, and 1, 16 and 32 users at 1 TB (DuckDB on its own storage also ran 64). Every engine here costs about the same per hour.

| Matched price ($3.69–3.92/h) | Lakeserve, 4 workers | ClickHouse on its own storage | DuckDB on its own storage | DuckDB on the same Iceberg data |
|---|--:|--:|--:|--:|
| Queries per hour at saturation, 100 GB | 24.6k | 13.2k (1.86×) | **64.7k** (2.6× fewer) | 23.8k (1.03×) |
| Queries per hour at saturation, 1 TB | 2.7k | 1.5k (1.82×) | **7.1k** (2.6× fewer) | not run |
| Slowest 5% of queries with 64 users, 100 GB | 17.9 s | 41.8 s (2.3×) | **8.7 s** (2.1× slower) | 31.3 s (1.75×) |

With 16 workers ($15/h), Lakeserve reaches 77.8k queries per hour at 100 GB and 10.4k at 1 TB. That is 1.2× and 1.46× DuckDB's best on its own storage, at 4× the price. Databricks and Snowflake did not run this test.

No engine returned an error, and every engine gave the same answer to every repeat of the same query.

---

## Correctness

Every TPC-DS answer from every engine is checked against DuckDB 2.0.1, run on the same data. An answer matches if it is equal, exactly or within 1e-4, with NULLs sorted as that engine's SQL dialect sorts them. Lakeserve's check accepts either NULL ordering. Each count covers every parameter set: 5 sets of 103 queries at 100 GB and 3 sets at 1 TB.

| Engine | TPC-DS 100 GB | TPC-DS 1 TB |
|---|--:|--:|
| Lakeserve | 507 / 515 match | 296 / 309 match |
| Databricks | 507 / 515 match | 299 / 309 match |
| ClickHouse on its own storage | 401 / 515 match, 9 queries fail | 238 / 309 match, 9 queries fail |
| ClickHouse on the same Iceberg data | 402 / 515 match, 9 queries fail | 238 / 309 match, 9 queries fail |
| DuckDB, both storage modes | 511 / 515 match | 306 / 309 match |

What the mismatches are:
- **Lakeserve and Databricks** differ from DuckDB on the same queries, apart from Lakeserve's q23b bug below. DuckDB reads q49 and q54 differently from the other engines; there, Lakeserve and Databricks give byte-identical answers. On q65, and on one q18 parameter set at 1 TB, rows tie at the LIMIT cutoff, so either answer is valid. q65 changes between runs of the same engine, DuckDB included.
- **ClickHouse** truncates decimal division to 2 places in most of its mismatches, and loses ROLLUP labels in q77 and q80. Its 9 failing queries are SQL it can't compile.
- **DuckDB** is the reference engine, so its own count mainly confirms that both of its storage modes and our loading agree. It differs only on q65.

> [!WARNING]
> One real bug: Lakeserve returns wrong answers for q23b at 1 TB, on every worker count and parameter set. It was introduced in lakeserve#364 and is still on main. Its times still count in the tables above (33.5 s on 4 workers, 9.4 s on 16), but they don't measure a correct answer. Leaving q23b out makes Lakeserve's 1 TB results slightly better, not worse: on 4 workers the typical query is 1.76 s instead of 1.81 s, and the suite takes 376 s instead of 410 s.

The other suites:
- **Dashboard race:** all four engines gave the same answers (370 pairs, 0 mismatches).
- **Snowflake comparison suite:** on the heavy set, Lakeserve, Snowflake and DuckDB gave the same answers on all 8 queries. Lakeserve's answers also match Snowflake's earlier answers on all 133 query and parameter combinations they share. DuckDB matched Lakeserve on every query in all six sets.
- **Many users:** every engine gave one answer per query across all users and levels.

---

<a id="where-lakeserve-still-loses"></a>

## Where Lakeserve loses

- **DuckDB on its own storage, everywhere at the same price.** It is 2.5–2.6× faster on a typical TPC-DS query at 100 GB and 1 TB, runs the whole suite in 1.86–2.27× less time, and served 2.6× as many queries per hour to many users (2026-11-29). On one m8gd.48xlarge ($11.07/h) it is also 1.18× faster on a typical 1 TB query than Lakeserve on 16 workers ($15/h). It runs on one machine, with no failover.
- **DuckDB on Iceberg at 100 GB:** its whole suite is 1.17× shorter, and it is 1.07× faster on the first read from S3. In the dashboard race it ties Lakeserve on the first read from S3.
- **ClickHouse on small filtered scans:** on its own storage it is faster on 30 of 94 queries at 1 TB, up to 11× on q03 ([details](#where-clickhouse-wins)).
- **Databricks Large and X-Large** finish the 1 TB suite sooner than Lakeserve on 4 workers, at 7–14× the hourly price.
- **Wrong answers for q23b at 1 TB** (lakeserve#364), described under [Correctness](#correctness).
- **h04 in the Snowflake suite** is 20% slower than on an earlier Lakeserve version. The cause is not known yet.
- **Snowflake 2X-Large** won h01 and one small query against the earlier Lakeserve version. That comparison hasn't been rerun.

Two earlier gaps were closed by changes merged on 2026-11-30. The union queries q75 and q05 used to run their final steps on the coordinator and didn't speed up with more workers. lakeserve#368 moves that work onto the workers: q75 at 1 TB went from 57 s to 8.7 s on 4 workers and to 2.4 s on 16, and takes 9.3 s on 4 workers on main as of 2026-11-30. q78 had a slow aggregation step that rebuilt its hash table each time it handed out a batch of groups. datafusion#126 took q78 at 1 TB on 4 workers from 140 s to 14.9 s; on main as of 2026-11-30 it takes 16.2 s, still faster than ClickHouse's 21.9 s. With both, no answer changed and no query was more than 10% slower after repeats. The one consistent slowdown is q77 at 100 GB on 16 workers, by about 10 ms.

---

## Known limitations

These are the points a careful reader is most likely to question. Each one says what we did and how much it matters.

<details>
<summary><b>Not an official TPC-DS result</b></summary>

TPC-DS is a trademark of the Transaction Processing Performance Council (TPC). These results are derived from TPC-DS and are not comparable to published TPC-DS results. We ran all 99 query templates (103 queries) on data from the official generator, but not the full specification. There is no data maintenance step, no throughput test as the specification defines it and no audit, and we don't report the TPC-DS metric.

</details>

<details>
<summary><b>We make Lakeserve</b></summary>

Contrast builds Lakeserve and ran every benchmark here. We know Lakeserve's settings far better than the other engines', and Lakeserve's numbers include fixes we made after profiling these benchmarks. The other engines ran their latest releases, with only the settings needed for correct answers and with result caches off. To keep this checkable, every query, raw timing, reference answer and run record is in this repo. The losses are listed in [Where Lakeserve loses](#where-lakeserve-loses).

</details>

<details>
<summary><b>Lakeserve still reuses some work between TPC-DS queries</b></summary>

Whole-result reuse was off. Lakeserve still reused, as shipped, the built side of some joins and the list of files a scan reads. A control pass with all cross-query reuse off changed the typical query by 3% at 100 GB (0.246 s to 0.253 s) and not at all at 1 TB (1.812 s to 1.806 s). In the dashboard race all reuse was off.

</details>

<details>
<summary><b>Databricks is timed and priced a little differently</b></summary>

- Its times come from Databricks' own query history. That leaves out the network trip and any wait on the client side, which favours Databricks slightly.
- It reads managed Delta in us-east-2, with the client in the same region. The other engines read data in us-west-2.
- Cost per run is the same calculation for every engine: time multiplied by hourly price. Databricks bills only while a warehouse runs, so in real use it can cost less when it sits idle. Self-managed machines only save that money if you stop them.
- Cold means a fresh warehouse, which always reads from S3. Databricks can't be restarted with its data still on local disk.

</details>

<details>
<summary><b>DuckDB's settings were our choice</b></summary>

- 64 threads and a 200 GiB memory limit on a machine with 256 GiB.
- The native DuckDB file was loaded without a sort order. ClickHouse's MergeTree tables are sorted, because MergeTree needs a sort key.
- On Iceberg, DuckDB could reuse table metadata for up to 60 s, as ClickHouse does. DuckDB's shipped default re-reads metadata on every query and is slower. Both are shown.
- Spilling DuckDB's Iceberg file cache to local disk is off by default. Both are shown.
- DuckDB runs inside the benchmark program, so its times include no network trip.

</details>

<details>
<summary><b>Some numbers are single samples</b></summary>

Warm times are the median of 3 runs at 100 GB and 2 runs at 1 TB. Cold runs, new-parameter runs and each many-users level are one sample each. Some queries switch between a fast and a slow mode with the same answer: ClickHouse on Iceberg runs q29 at 1 TB in about 5 s or about 312 s. Reruns of ClickHouse and Databricks a few days apart reproduced the earlier numbers within ±6%. Lakeserve's 1 TB suite on 4 workers took 385 s on one set of machines (2026-11-29) and 410 s on another (2026-11-30). Run alternately on the same machines, the two versions took the same time on the queries that looked slower.

</details>

<details>
<summary><b>The dashboard race and the Snowflake suite are our own tests</b></summary>

We chose the data, the queries and the machine sizes. The race runs on small 4-vCPU machines with light dashboard queries. Databricks Small costs $8.40/h against $0.23/h for the other engines, so the race isn't price-matched for Databricks.

</details>

<details>
<summary><b>Rerunning needs your own copy of the data</b></summary>

The S3 buckets named under [Rerunning a benchmark](#rerunning-a-benchmark) are private. To rerun, generate the data with `scripts/infra/gen.sh` (official TPC-DS generator to Parquet) and `scripts/infra/ice.sh` (Parquet to Iceberg).

</details>

---

## How it was measured

| | |
|---|---|
| **Data** | Generated with the official TPC-DS tools and written as Parquet. Lakeserve reads Iceberg in S3. ClickHouse and DuckDB were each run twice: on their own storage on local NVMe, and reading Lakeserve's Iceberg tables in S3. Databricks uses managed Delta tables. |
| **Queries** | All 99 TPC-DS templates (103 queries), each generated with up to 5 parameter sets. Only the SQL dialect changes between engines. |
| **Warm** | The same queries repeated: 3 runs at 100 GB and 2 at 1 TB, then the median of each query's runs. |
| **New parameters each run** | Four more parameter sets at 100 GB and two at 1 TB, each run once, so no query text repeats. |
| **Cold** | Every process restarted and the operating system's file cache dropped, so nothing is held in memory, then each query ran once. *Cold, data on local disk:* the data stays on local NVMe. That means ClickHouse's and DuckDB's own tables, ClickHouse's Iceberg cache, and Lakeserve's block cache, which made 0 data reads from S3 on that run (checked). *Cold, first read from S3:* local data caches are wiped too: Lakeserve's block cache, ClickHouse's Iceberg cache, DuckDB's memory, and a fresh Databricks warehouse. |
| **Fairness** | Result caches were off on every engine. In TPC-DS, Lakeserve still reused join inputs between queries; turning that off too changes its typical query by 3% at 100 GB and not at all at 1 TB. In the dashboard race all reuse was off. Lakeserve and ClickHouse were timed by a client machine in the same AWS zone. Databricks times come from its own query history. DuckDB ran inside the benchmark program. |
| **Hardware** | Lakeserve: one m8gd.xlarge coordinator and 4, 8 or 16 m8gd.4xlarge workers (16 vCPUs each). ClickHouse and DuckDB: one m8gd.16xlarge (64 vCPUs); DuckDB also ran on one m8gd.48xlarge (192 vCPUs). All in AWS us-west-2, except Databricks (us-east-2) and the dashboard race (us-east-1). |
| **Prices** | AWS on-demand list prices for Lakeserve, ClickHouse and DuckDB, which assume the machines are always on, even where cheaper Spot machines ran. Databricks list price is $0.70 per DBU, billed only while a warehouse runs. Snowflake is $3 per credit. |
| **Samples** | Cold runs and new-parameter runs are single passes. Each many-users level is one 300 s sample. A Lakeserve query that looked more than 10% slower than before was rerun, alternating versions on the same machines. |

The written records in [`reports/`](reports/) hold the full detail: exact builds, per-query times and caveats. [`reports/README.md`](reports/README.md) indexes them.

## What's in this repo

```text
harness/      the benchmark runner, answer checker and analysis scripts
scripts/      cluster setup, data generation and the scripts each run used
queries/      every query each engine ran, by engine and parameter set
oracle/       DuckDB's reference answers (compressed)
runs/         raw per-query timings and logs for every run
reports/      one written record per run
bench/        Lakeserve's own benchmarks, its checks against Spark and the scoreboard
ci/           the nightly checks, which run the suites of bench/verify
```

`bench/` and `ci/` came from Lakeserve's repository ([bench/README.md](bench/README.md)).
`ci/nightly.sh` runs the suites of [bench/verify](bench/verify) every night on Lakeserve's build
host, and expects Lakeserve and its forks of DataFusion and arrow-rs checked out beside this
repository. [bench/scoreboard](bench/scoreboard/README.md) measures a build of Lakeserve's main
against its last release on a host it starts, and is run by hand.

## Rerunning a benchmark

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
| DuckDB | `DUCKDB_STORAGE` (`parquet`, `native` or `iceberg`), `DUCKDB_THREADS`, `DUCKDB_MEMORY_LIMIT`, `DUCKDB_ICEBERG_STALENESS`, `DUCKDB_SPILL=1` (spill the Iceberg file cache to disk) |

The data is in `s3://lakeserve-bench-289473115160-usw2/tpcds-bench/` (Parquet and Iceberg, us-west-2) and `s3://lakeserve-bench-289473115160-use2/tpcds-bench/` (Parquet and Delta, us-east-2). Both buckets are private, so to rerun from scratch, generate your own copy as described under [Known limitations](#known-limitations). No secrets are committed.
