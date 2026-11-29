<p align="center">
  <img src="docs/assets/lakeserve-benchmarks-banner.svg" alt="Contrast Lakeserve Benchmarks" width="100%">
</p>

<h1 align="center">Contrast Lakeserve Benchmarks</h1>

<p align="center">
  Lakeserve against ClickHouse, Databricks SQL, Snowflake and DuckDB,<br>
  with every query, reference answer, raw run and written record.
</p>

<p align="center">
  <a href="#vs-clickhouse">ClickHouse</a> ·
  <a href="#vs-databricks">Databricks</a> ·
  <a href="#vs-snowflake">Snowflake</a> ·
  <a href="#vs-duckdb">DuckDB</a> ·
  <a href="#correctness">Correctness</a> ·
  <a href="#how-it-was-measured">Method</a>
</p>

---

## Scoreboard

| Platform | Best result | Benchmarks run |
|---|---|---|
| [**ClickHouse**](#vs-clickhouse) | **9× faster** on the whole TPC-DS 1 TB suite, same Iceberg data, same price | Dashboard queries · TPC-DS 100 GB and 1 TB, on Iceberg and on its own storage · many users |
| [**Databricks**](#vs-databricks) | **8.5× faster** on a typical TPC-DS 100 GB query, same price | Dashboard queries · TPC-DS 100 GB and 1 TB, warehouse sizes M, L, XL |
| [**Snowflake**](#vs-snowflake) | **2.1× faster** on the heavy queries and **13× cheaper** per run, on about the same hardware | Snowflake comparison suite (scale factor 1) |
| [**DuckDB**](#vs-duckdb) | **2.3× faster** on the same Iceberg data (provisional, [see note](#the-iceberg-race-every-engine)) | Dashboard queries |

**How to read the numbers:**
- **×** is how many times faster or cheaper Lakeserve is.
- **Typical query** is the geometric mean of the per-query times, so one huge query can't skew it.
- **Whole suite** is the total time to run every query once.
- **Cost** is time multiplied by the hourly price.
- Times are warm (data already read once, caches full) unless marked cold. No engine was allowed to return a cached result, except Lakeserve in the dashboard race ([see note](#the-iceberg-race-every-engine)).
- Lakeserve's TPC-DS numbers include lakeserve#367, which isn't merged yet. Without it, Lakeserve is 9% slower on a typical 100 GB query and 19% slower at 1 TB.

---

## vs ClickHouse

Every benchmark run against ClickHouse:

| Benchmark | How ClickHouse read the data | Machines | Lakeserve result |
|---|---|---|---|
| Dashboard queries, 100M events | Same Iceberg table in S3 | One 4-vCPU machine each, $0.23/h | **8.4×** faster typical, **6.0×** faster total (provisional) |
| TPC-DS 1 TB | Same Iceberg tables in S3 | Lakeserve 4 workers ($3.92/h) vs one m8gd.16xlarge ($3.69/h) | **1.6×** faster typical, **9.0×** faster suite, **8.5×** cheaper |
| TPC-DS 100 GB | Same Iceberg tables in S3 | Same as above | **1.65×** faster typical, **3.9×** faster suite, **3.7×** cheaper |
| TPC-DS 1 TB | Its own MergeTree tables on local NVMe | Same as above | **1.04×** faster typical, **5.4×** faster suite, **5.1×** cheaper |
| TPC-DS 100 GB | Its own MergeTree tables on local NVMe | Same as above | **1.17×** faster typical, **4.1×** faster suite, **3.8×** cheaper |
| Many dashboard users, 100 GB and 1 TB | Its own MergeTree tables on local NVMe | Same as above | **1.75–1.9×** more queries per hour |

On the same Iceberg data, Lakeserve wins every measure, cold start included. On its own local storage, ClickHouse is about even with Lakeserve on a typical query, both warm and from a cold start over local disk, but Lakeserve still finishes the whole suite 4–5× sooner.

### TPC-DS 1 TB

| Engine | $/h | Typical query | Whole suite | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | **2.08 s** | **548 s** | **2.11 s** | **2.38 s** | **$0.60** |
| **Lakeserve, 8 workers** | 7.61 | **1.18 s** | **267 s** | | 1.40 s | **$0.56** |
| **Lakeserve, 16 workers** | 15.00 | **0.71 s** | **151 s** | | 0.95 s | **$0.63** |
| ClickHouse on Iceberg | 3.69 | 3.26 s (1.6×) | 4,936 s (9.0×) | | 3.87 s (1.6×) | $5.06 (8.5×) |
| ClickHouse on its own storage | 3.69 | 2.17 s (1.04×) | 2,955 s (5.4×) | 2.24 s (1.06×) | | $3.03 (5.1×) |

Each × compares the row with Lakeserve on 4 workers. The two cold columns are explained under [How it was measured](#how-it-was-measured). Compare each engine only within one column: an earlier version of this table set ClickHouse's local-disk cold against Lakeserve's S3 cold, which made ClickHouse look faster.

### TPC-DS 100 GB

| Engine | $/h | Typical query | Whole suite | Cold, data on local disk | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | **0.275 s** | **50 s** | **0.327 s** | **0.455 s** | **$0.055** |
| **Lakeserve, 16 workers** | 15.00 | **0.151 s** | **24 s** | | 0.299 s | $0.10 |
| ClickHouse on Iceberg | 3.69 | 0.455 s (1.65×) | 197 s (3.9×) | | 0.642 s (1.4×) | $0.20 (3.7×) |
| ClickHouse on its own storage | 3.69 | 0.321 s (1.17×) | 204 s (4.1×) | 0.331 s (1.01×) | | $0.21 (3.8×) |

Reading everything from S3 for the first time adds 10–23% to Lakeserve's typical query compared with a cold start over local disk.

### Biggest wins: large joins at 1 TB

| Query | Lakeserve, 4 workers | ClickHouse on Iceberg | ClickHouse on its own storage |
|---|--:|--:|--:|
| q95 | **1.5 s** | 395 s (263×) | 610 s (406×) |
| q14b | **27 s** | 1,135 s (42×) | 1,498 s (55×) |
| q67 | **56 s** | 449 s (8.0×) | 432 s (7.7×) |
| q72 | **2.7 s** | 66 s (24×) | 24 s (8.7×) |
| q38 | **3.8 s** | 14 s (3.7×) | 15 s (4.0×) |

### Dashboard queries (the Iceberg race)

Ten dashboard questions over 100M product events and 553k users. Both engines read the same Iceberg table in S3, each on its own 4-vCPU machine. Lakeserve is **8.4×** faster on a typical question, from 1.9× to 20× per question, and **6.0×** faster over all ten (3.0 s vs 18.0 s). The per-question times are in [the full race table](#the-iceberg-race-every-engine). These figures are provisional: in this race Lakeserve could reuse whole results and ClickHouse had no local cache, so it will be re-recorded.

### Many users at once

Simulated BI users each run a mix of 21 TPC-DS report queries back to back. Lakeserve uses 4 workers, at the same price as ClickHouse on its own storage.

| | Lakeserve | ClickHouse | × |
|---|--:|--:|--:|
| Queries per hour at saturation, 100 GB | **23.6k** | 13.5k | **1.75×** more |
| Queries per hour at saturation, 1 TB | **2.7k** | 1.4k | **1.9×** more |
| Slowest 5% of queries with 64 users, 100 GB | **18 s** | 44 s | **2.4×** faster |

With 16 workers, Lakeserve reaches 75k queries per hour at 100 GB.

### Where ClickHouse wins

- **q78:** 21 s on ClickHouse against 139 s on Lakeserve with 4 workers. The cause is a bug, and a fix that takes Lakeserve to 15 s is tested but not merged ([details](#where-lakeserve-still-loses)).
- **Small queries such as q22 and q39:** 0.15–0.8 s on ClickHouse against about 1–2.5 s on Lakeserve.
- **Failing queries:** ClickHouse can't run 9 of the 103 queries at all. Comparisons use the 94 that every engine answered.

---

## vs Databricks

Every benchmark run against Databricks SQL Serverless (Photon):

| Benchmark | Matchup | Lakeserve result |
|---|---|---|
| Dashboard queries, 100M events | Lakeserve 4 vCPU ($0.23/h) vs Databricks Small ($8.40/h, its own loaded copy) | **5.5×** faster typical, **3.5×** faster total, at **1/36** of the price |
| TPC-DS 100 GB, same price | Lakeserve 16 workers ($15/h) vs Medium ($16.80/h) | **8.5×** faster typical, **5.9×** faster suite, **6.7×** cheaper |
| TPC-DS 100 GB vs the biggest size | Lakeserve 16 workers ($15/h) vs X-Large ($56/h) | **7.6×** faster typical, **5.2×** faster suite, **19×** cheaper |
| TPC-DS 1 TB, same price | Lakeserve 16 workers ($15/h) vs Medium ($16.80/h) | **4.7×** faster typical, **2.9×** faster suite, **3.3×** cheaper |
| TPC-DS 1 TB vs the biggest size | Lakeserve 16 workers ($15/h) vs X-Large ($56/h) | **2.9×** faster typical, **1.6×** faster suite, **6.0×** cheaper |

### TPC-DS 1 TB

| Engine | $/h | Typical query | Whole suite | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | 2.08 s | 548 s | 2.38 s | **$0.60** |
| **Lakeserve, 8 workers** | 7.61 | 1.18 s | 267 s | 1.40 s | **$0.56** |
| **Lakeserve, 16 workers** | 15.00 | **0.71 s** | **151 s** | **0.95 s** | **$0.63** |
| Databricks Medium | 16.80 | 3.31 s (4.7×) | 439 s (2.9×) | 3.91 s (4.1×) | $2.05 (3.3×) |
| Databricks Large | 28.00 | 2.42 s (3.4×) | 301 s (2.0×) | 3.04 s (3.2×) | $2.34 (3.7×) |
| Databricks X-Large | 56.00 | 2.04 s (2.9×) | 242 s (1.6×) | 2.87 s (3.0×) | $3.76 (6.0×) |

Each × compares the row with Lakeserve on 16 workers, the closest in price to Databricks Medium.

### TPC-DS 100 GB

| Engine | $/h | Typical query | Whole suite | Cold, first read from S3 | Cost per suite |
|---|--:|--:|--:|--:|--:|
| **Lakeserve, 4 workers** | 3.92 | 0.275 s | 50 s | 0.455 s | **$0.055** |
| **Lakeserve, 16 workers** | 15.00 | **0.151 s** | **24 s** | **0.299 s** | $0.10 |
| Databricks Medium | 16.80 | 1.28 s (8.5×) | 144 s (5.9×) | 1.72 s (5.8×) | $0.67 (6.7×) |
| Databricks Large | 28.00 | 1.21 s (8.0×) | 133 s (5.5×) | 1.60 s (5.4×) | $1.03 (10×) |
| Databricks X-Large | 56.00 | 1.14 s (7.6×) | 126 s (5.2×) | 1.64 s (5.5×) | $1.95 (19×) |

At 100 GB, a bigger Databricks warehouse barely helps: X-Large costs 3.3× more per hour than Medium and is 1.12× faster.

### Where Databricks wins

Every Databricks size finishes the 1 TB suite sooner than Lakeserve on 4 workers: 242–439 s against 548 s. Those warehouses cost 4–14× more per hour, so each run still costs 3.4–6.3× more than on Lakeserve.

> [!NOTE]
> Databricks times come from its own query history. The other engines are timed by a client in the same AWS zone. Databricks reads managed Delta in us-east-2. Its prices are list prices ($0.70 per DBU), billed only while a warehouse runs.

---

## vs Snowflake

A separate test from TPC-DS: the Snowflake comparison suite at scale factor 1, run over our own security dataset (CVEs, scanners, exposure history). It has a standard set of 11 queries and a heavy set of 8, and each figure is the total time for the set. Snowflake reads its own native tables and Lakeserve reads Iceberg in S3. Result reuse is off on both engines. Snowflake was not part of the TPC-DS runs.

Snowflake doesn't publish warehouse hardware, but 2X-Large is usually put at about 256 vCPUs, which makes Large about 64, the same as Lakeserve's 4 workers. So these are matchups on about the same hardware, and Snowflake charges about 6× more per hour for it.

### Current Lakeserve vs Snowflake Large

Rerun on 2026-11-28, both engines side by side.

| Heavy queries, same text each run | Earlier Lakeserve | Current Lakeserve | Snowflake Large | × |
|---|--:|--:|--:|--:|
| h01 | 11.97 s | **6.71 s** | 10.77 s | **1.6×** faster |
| h02 | 14.65 s | **5.37 s** | 12.37 s | **2.3×** faster |
| All 8 heavy queries | 98.0 s | **71.1 s** | 148.3 s | **2.1×** faster |
| Cost per run | $0.11 | **$0.076** | $0.99 | **13×** cheaper |

Snowflake's account hit its credit limit after 3 of the 5 rounds, so this comparison covers only the heavy set. Snowflake's times are within 2% of its earlier ones. On its own, current Lakeserve also improved on the other sets:
- **Standard queries:** 24.1 s, down from 28.4 s.
- **Standard queries, new parameters each run:** 23.9 s, down from 27.0 s.
- **Heavy queries, new parameters each run:** 84.8 s, down from 95.6 s.

Across 12 parameter variants per query, every Lakeserve answer it was checked on matched Snowflake's.

### Earlier Lakeserve build (2026-11-25)

| Lakeserve 4 workers ($3.87/h) vs Snowflake Large ($24/h) | Lakeserve | Snowflake | Faster | Cost per run | Cheaper |
|---|--:|--:|--:|--:|--:|
| Standard queries | **28.4 s** | 52.2 s | **1.8×** | **$0.031** vs $0.35 | **11×** |
| Heavy queries | **98.0 s** | 145.8 s | **1.5×** | **$0.11** vs $0.97 | **9.3×** |
| Standard, new parameters each run | **27.0 s** | 49.4 s | **1.8×** | **$0.029** vs $0.33 | **11×** |
| Heavy, new parameters each run | **95.6 s** | 169.2 s | **1.8×** | **$0.10** vs $1.13 | **11×** |

| Lakeserve 4× m8gd.16xlarge ($15/h) vs Snowflake 2X-Large ($96/h) | Lakeserve | Snowflake | Faster | Cost per run | Cheaper |
|---|--:|--:|--:|--:|--:|
| Standard queries | **10.2 s** | 20.4 s | **2.0×** | **$0.043** vs $0.54 | **13×** |
| Heavy queries | **33.1 s** | 39.7 s | **1.2×** | **$0.14** vs $1.06 | **7.7×** |
| Standard, new parameters each run | **10.3 s** | 19.2 s | **1.9×** | **$0.043** vs $0.51 | **12×** |
| Heavy, new parameters each run | **32.7 s** | 48.2 s | **1.5×** | **$0.14** vs $1.29 | **9.5×** |

### Where Snowflake wins

- **h01 and h02 on the earlier build:** Snowflake Large won both (10.6 s vs 12.0 s, 12.5 s vs 14.7 s), and 2X-Large won h01 (4.0 s vs 6.1 s). The join's runtime filter was being thrown away, so h01 shuffled 31 GB per worker. With that fixed in lakeserve#359, h01 shuffles 6 GB and current Lakeserve wins both against Large. 2X-Large hasn't been rerun.
- **One small query on the earlier build:** with new parameters each run, 2X-Large answers q01 in 0.36 s against 0.48 s.

There are no blowup queries in this suite, as there are against ClickHouse in TPC-DS, so the totals stay close to the typical per-query margin.

---

## vs DuckDB

The only DuckDB comparison is the dashboard race, whose figures are provisional ([see note](#the-iceberg-race-every-engine)). Both engines read the same Iceberg table in S3 with 4 cores. Lakeserve is **2.3×** faster on a typical question (1.2–5.3× per question) and **1.7×** faster over all ten (3.0 s vs 5.0 s). DuckDB also serves as the reference engine for every correctness check.

---

## The Iceberg race, every engine

Ten dashboard questions over 100M product events and 553k users. Lakeserve, ClickHouse and DuckDB read the same Iceberg table in S3. Databricks reads its own loaded copy. Each engine runs alone, and each figure is the median of 5 rounds after a warm-up. Every engine returned the same answers. This race is shown on the compare page and was recorded on 2026-11-20.

> [!WARNING]
> This race isn't like for like yet. It ran through the live demo service, where Lakeserve had its default whole-result reuse on, while ClickHouse's `icebergS3` had no local cache and re-read S3 every round. Treat its multipliers as provisional until it is re-recorded with reuse off on Lakeserve and a file cache on ClickHouse.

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
| **Typical question** | | **8.4×** | **2.3×** | **5.5×** |
| **All ten** | **3.0 s** | 18.0 s (6.0×) | 5.0 s (1.7×) | 10.4 s (3.5×) |

Machines and prices:
- **Lakeserve:** an m8gd.xlarge (4 vCPUs, NVMe cache) at $0.23/h.
- **ClickHouse 25.8:** an m8gd.xlarge at $0.23/h, reading the table with `icebergS3`.
- **DuckDB:** 4 threads at $0.18/h.
- **Databricks:** a Serverless Small warehouse at $8.40/h.

Snowflake's login had expired when the race was recorded, so it has no times. The raw recording is [`reports/raw/2026-11-20-iceberg-race.json`](reports/raw/2026-11-20-iceberg-race.json).

---

## Correctness

Every answer from every engine is checked against DuckDB, run on the same data.

| Engine | TPC-DS 100 GB | TPC-DS 1 TB |
|---|--:|--:|
| Lakeserve | 507 / 515 match | 300 / 309 match |
| Databricks | 507 / 515 match | 299–300 / 309 match |
| ClickHouse (on Iceberg and on its own storage) | 403 / 515 match | 238 / 309 match, 9 queries fail |

The answers Lakeserve and Databricks get "wrong" are the same ones, and the two engines give identical answers on them. DuckDB reads queries q49 and q54 differently. On q65, and on q18 for Databricks, rows tie at the LIMIT cutoff, so either answer is valid.

> [!WARNING]
> One real bug: the current Lakeserve main returns wrong answers for q23b at 1 TB. It was introduced in lakeserve#364. Its timings still count in the tables above.

### Where Lakeserve still loses

- **Two union-heavy queries (q75, q05):** they run their final step on the coordinator, so they don't speed up with more workers. A fix that moves that work onto the workers is tested but not merged. It takes q75 at 1 TB from 61 s to 2.4 s on 16 workers, and from 51 s to 8.6 s on 4. With it, answers are identical and no other benchmark slows down.
- **q78:** the slowness comes from a bug in the first aggregation step. Each time it hands out a batch of groups, it shifts every remaining group and rebuilds its hash table. A one-function fix takes q78 at 1 TB on 4 workers from 140 s to 15 s, faster than ClickHouse's 21 s. It is tested but not merged.
- **Small queries:** they carry about 1 s of fixed latency.

---

## How it was measured

| | |
|---|---|
| **Data** | Generated with the official TPC-DS tools and written as Parquet. Lakeserve reads Iceberg on S3. ClickHouse was run twice: once on its own MergeTree tables on local NVMe, and once reading Lakeserve's Iceberg tables in S3. Databricks uses managed Delta. |
| **Queries** | All 99 TPC-DS templates (103 queries), each generated with up to 5 parameter sets. Only the SQL dialect changes between engines. |
| **Warm** | The same queries repeated: 3 runs at 100 GB (median), 2 at 1 TB (mean). |
| **New parameters** | Four more parameter sets at 100 GB and two at 1 TB, each run once, so no query text repeats. |
| **Cold** | Every process restarted and the OS page cache dropped, so nothing is held in memory, then each query ran once. *Cold, data on local disk:* the data stays on local NVMe. That means ClickHouse's own tables, and Lakeserve's block cache, which made zero S3 data reads (checked). *Cold, first read from S3:* local data caches are wiped too: Lakeserve's block cache, ClickHouse's Iceberg file cache, and a fresh Databricks warehouse. |
| **Fairness** | Result caches were off on every engine in TPC-DS and the Snowflake suite; the dashboard race is the exception. Lakeserve's join-build reuse stays on, and turning it off changes the typical query by 4% at 100 GB and not at all at 1 TB. One client in the same AWS zone timed every engine, except Databricks, which is timed by its own query history. |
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
