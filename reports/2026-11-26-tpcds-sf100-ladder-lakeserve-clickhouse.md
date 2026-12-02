# TPC-DS SF100: Lakeserve 4/8/16 workers vs self-hosted ClickHouse, cold, warm and fuzzed (EMBB-113)

**Question.** At SF100, how does Lakeserve on Iceberg/S3 scale over 4, 8 and 16 workers, and how does it compare with self-hosted ClickHouse at a matched hourly price, cold, warm and on parameters it has not seen? Databricks serverless was planned in the same run but is blocked (the account is inactive, see Caveats).

## Builds
- **Lakeserve** contrastdata/lakeserve main `ca6462de` (#358, includes #359 runtime filters on large builds and #361/#362), DataFusion fork `e3d73306` and arrow-rs fork `7d1954a` (the pins CI builds against), profile `fast-release`. Binary sha256 `045fc0f9c1af04f8a3625cc6b935235fde4e3bf471b52c369db08a1f04346a87` at s3://lakeserve-bench-289473115160-usw2/tmp/tpcdsbench-bin/main13/.
- **ClickHouse** 26.11.2.4 (official apt `stable`), default settings except: `use_query_cache=0`, `join_use_nulls=1`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty=1`, `cast_keep_nullable=1`, `prefer_column_name_to_alias=1` (SQL-standard semantics), `max_memory_usage=0`.
- **Oracle** DuckDB 2.0.1 over the same Parquet, once with Spark's NULL order (for Lakeserve) and once with NULLS LAST (ClickHouse's).

## Hardware and price (us-west-2, on-demand list)
- **Lakeserve:** coordinator m8gd.xlarge ($0.231/h) plus 4, 8 or 16 m8gd.4xlarge workers ($0.923/h each; run as Spot, priced here at on-demand). 4w = $3.92/h, 8w = $7.61/h, 16w = $15.0/h. NVMe block cache at 60% of each node's disk, `memory.fraction 0.85`.
- **ClickHouse:** one m8gd.16xlarge (64 vCPU, 256 GB, 2 NVMe in RAID0) at $3.69/h, priced against Lakeserve 4w.
- **Client:** a separate m8gd.xlarge in the same AZ (us-west-2a) that does nothing else. Lakeserve goes over Spark Connect (every row is returned; the HTTP endpoint caps results at 10,000 rows, so it is not used), ClickHouse over HTTP.

## Data
TPC-DS SF100 from tpcds-kit dsdgen (gregrahn/tpcds-kit), 16-way parallel, converted to ZSTD Parquet. Row counts match the spec (store_sales 287,997,024). Each engine reads its native layout as loaded, with no sorting or partitioning beyond what is listed:
- **Lakeserve:** Iceberg v2 in Glue `lakeserve_tpcds_bench_sf100` (written by Spark 4.1.4 / Iceberg 1.12 CTAS, 256 MB target files, unpartitioned) at s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/.
- **ClickHouse:** MergeTree `tpcds_sf100` on local NVMe, ORDER BY each table's TPC-DS primary key, all merges finished before the runs.
- **Source Parquet:** s3://lakeserve-bench-289473115160-usw2/tpcds-bench/parquet/sf100/ (and a us-east-2 copy for Databricks).

## Protocol
- **Queries:** dsqgen (netezza dialect) gives the qualification parameter set plus four seeds (11, 23, 37, 59), 103 statements each (q14, q23, q24 and q39 have two). Between engines only the syntax changes: interval literals, quoted aliases (backticks for Lakeserve), zero-padded date literals, lower-case identifiers for ClickHouse, and q90's alias `at` renamed `at1`.
- **Cold:** stop every node, empty Lakeserve's block cache, drop the OS page cache, restart (ClickHouse: restart, which empties its mark and uncompressed caches, plus a page-cache drop). Then one pass of the qualification set in order. This is a cold power run: later statements can find dimension blocks earlier ones cached.
- **Warm:** three more passes of the same statements, median per statement.
- **Fuzz:** right after, one pass of each of the four other seeds; per statement the geomean over the seeds. No statement text repeats, so no result cache could answer.
- **Caching:** complete-result reuse is off (Lakeserve `lakeserve.reuse.rows = false` per session; ClickHouse `use_query_cache=0`). Data caches stay as shipped: Lakeserve's NVMe block cache and hash-join build reuse (`join_builds = auto`, subplans off by default), ClickHouse's mark cache and the page cache. One client session per engine runs statements sequentially, concurrency 1, with no other load on any node.
- **Timeout:** 900 s per statement. None was hit.

## Results (seconds)
Geomeans are over the 94 statements both engines answered. "Both correct" leaves out the 17 statements where ClickHouse's answers differ from the oracle on some seed (and q49/q54, see below), which leaves 77.

| SF100 | price/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum | geo, both correct (warm / fuzz) |
|---|---|---|---|---|---|---|---|---|
| Lakeserve 4w | $3.92 | 0.495 | 91.6 | 0.301 | 66.5 | 0.321 | 70.2 | 0.290 / 0.305 |
| Lakeserve 8w | $7.61 | 0.377 | 73.4 | 0.217 | 50.5 | 0.232 | 52.5 | 0.210 / 0.222 |
| Lakeserve 16w | $15.0 | 0.306 | 64.7 | 0.182 | 43.9 | 0.194 | 46.1 | 0.177 / 0.183 |
| ClickHouse m8gd.16xlarge | $3.69 | 0.331 | 191.8 | 0.321 | 203.7 | 0.327 | 221.2 | 0.314 / 0.318 |

At matched price (Lakeserve 4w against ClickHouse), Lakeserve is about even on warm and fuzzed geomean (0.30 vs 0.32 s) and 3.1× faster on total warm time (66.5 vs 203.7 s), but slower on cold geomean (0.50 vs 0.33 s), because every cold statement starts by reading from S3. Going from 4 to 16 workers cuts the warm geomean by 40% and the warm total by 34%.

## Correctness
- **Lakeserve:** 507 of 515 statement answers (all five seeds) match the DuckDB oracle, identical or within 1e-4. The 8 that differ are q49 and q54 on every seed, and both are SQL-semantics differences, not bugs. In q49, decimal-division precision moves rank ties. In q54, `CAST(x AS INT)` truncates in Spark-style engines and rounds in DuckDB. No errors.
- **ClickHouse:** 403 of 515 match. 9 statements fail on every seed (45 errors): q14a (a subquery needs an alias), q33, q56, q60 and q71 (an alias resolves to a column that is not under aggregation), q47 and q57 (window scoping), q58 (ambiguous identifier) and q75 (Variant type in sum). 67 answers across 17 statements differ: q02, q04, q05, q12, q20, q31, q36, q49, q54, q59, q61, q65, q66, q77, q78, q80 and q98. Most come from ClickHouse's decimal division, which keeps the dividend's scale and truncates ratios to 2 decimals. That changes comparisons and row sets, for example q31 returns 259 rows instead of 275 and q04 returns other customers.

## Profile of the gaps
- **Coordinator-bound plans.** q28 (7.5/8.0/7.9 s at 4/8/16 workers vs ClickHouse 0.93) and q88 (8.3 s at every size vs 1.5) do not scale at all. During q28+q88 the coordinator burned 63 CPU-seconds, saturating its 4 vCPUs, against 1–5 per worker. EXPLAIN shows `Placement: fan_out(16), partial`: only the innermost probe branch of the cross-joined scalar aggregates becomes a stage, and the build side of every CrossJoinExec runs whole on the coordinator. In q28 that is 5 of its 6 store_sales scans, in q88 7 of 8. The same pattern leaves fact scans on the coordinator in q61 and q90 (cross joins), in q06, q09, q14b, q44 and q54 (scalar subqueries) and in q05 and q77 (union branches). Every other statement places fully on the workers. A fix is in progress (stage the build sides and subquery inputs that read files).
- **Latency-bound inventory queries.** q22 (1.3–1.4 s at every size vs ClickHouse 0.30) and q39a/b (about 1.0 s vs 0.15) place fully on the workers. At 16 workers q22 used 35 worker CPU-seconds in 1.4 s, about 10% of the cluster, so the cost is stage latency rather than compute. Not yet profiled deeper.
- **Cold reads.** Cold-pass statements on small or medium scans pay S3 first-read latency (q03 1.20 s cold vs 0.14 warm). ClickHouse reads local NVMe.
- **Where Lakeserve leads:** join-heavy statements, such as q95 and q14b (more than 40× faster warm), q67 (about 10×), and q18, q38 and q87 (4–6×).

## Per statement (s)
Cold is the single cold pass, warm the median of 3, fuzz the geomean over 4 seeds. ERR means the statement failed.

| q | LS 4w cold | LS 4w warm | LS 4w fuzz | LS 8w warm | LS 16w warm | LS 16w fuzz | CH cold | CH warm | CH fuzz |
|---|---|---|---|---|---|---|---|---|---|
| q01 | 1.52 | 0.14 | 0.30 | 0.21 | 0.19 | 0.29 | 0.15 | 0.12 | 0.11 |
| q02 | 1.34 | 0.15 | 0.18 | 0.12 | 0.12 | 0.14 | 0.28 | 0.25 | 0.25 |
| q03 | 1.20 | 0.14 | 0.11 | 0.09 | 0.06 | 0.06 | 0.03 | 0.02 | 0.02 |
| q04 | 3.39 | 2.63 | 2.79 | 1.72 | 1.15 | 1.20 | 2.97 | 2.82 | 2.82 |
| q05 | 2.60 | 1.36 | 1.37 | 1.39 | 1.43 | 1.42 | 0.52 | 0.46 | 0.47 |
| q06 | 0.96 | 0.15 | 0.14 | 0.11 | 0.10 | 0.08 | 0.19 | 0.19 | 0.18 |
| q07 | 1.14 | 0.32 | 0.32 | 0.20 | 0.12 | 0.12 | 0.48 | 0.42 | 0.42 |
| q08 | 0.50 | 0.20 | 0.18 | 0.13 | 0.10 | 0.10 | 0.24 | 0.18 | 0.24 |
| q09 | 1.31 | 0.93 | 0.99 | 0.54 | 0.35 | 0.37 | 1.13 | 1.15 | 1.13 |
| q10 | 0.22 | 0.16 | 0.18 | 0.11 | 0.17 | 0.17 | 0.30 | 0.31 | 0.31 |
| q11 | 1.67 | 1.67 | 1.63 | 0.99 | 0.63 | 0.64 | 1.83 | 1.84 | 1.86 |
| q12 | 0.08 | 0.05 | 0.06 | 0.04 | 0.05 | 0.05 | 0.09 | 0.08 | 0.08 |
| q13 | 0.91 | 0.43 | 0.51 | 0.24 | 0.15 | 0.17 | 0.70 | 0.76 | 0.69 |
| q14a | 3.96 | 3.64 | 3.59 | 2.05 | 1.43 | 1.48 | ERR | ERR | ERR |
| q14b | 2.74 | 2.67 | 2.59 | 1.49 | 1.07 | 1.04 | 88.38 | 96.55 | 112.08 |
| q15 | 0.17 | 0.09 | 0.07 | 0.09 | 0.09 | 0.07 | 0.11 | 0.10 | 0.11 |
| q16 | 0.80 | 0.15 | 0.29 | 0.13 | 0.12 | 0.22 | 0.32 | 0.27 | 0.23 |
| q17 | 0.58 | 0.39 | 0.39 | 0.29 | 0.22 | 0.21 | 0.51 | 0.50 | 0.52 |
| q18 | 0.76 | 0.15 | 0.21 | 0.13 | 0.12 | 0.15 | 0.91 | 0.94 | 1.03 |
| q19 | 0.19 | 0.19 | 0.18 | 0.12 | 0.09 | 0.09 | 0.11 | 0.10 | 0.09 |
| q20 | 0.48 | 0.08 | 0.06 | 0.08 | 0.07 | 0.06 | 0.08 | 0.08 | 0.08 |
| q21 | 1.67 | 0.07 | 0.06 | 0.07 | 0.07 | 0.07 | 0.05 | 0.05 | 0.05 |
| q22 | 1.54 | 1.34 | 1.39 | 1.38 | 1.42 | 1.42 | 0.33 | 0.30 | 0.37 |
| q23a | 3.73 | 3.68 | 4.03 | 2.34 | 1.77 | 1.77 | 2.62 | 2.65 | 3.10 |
| q23b | 3.71 | 3.60 | 4.04 | 1.97 | 1.27 | 1.50 | 2.65 | 2.65 | 3.10 |
| q24a | 0.45 | 0.56 | 0.49 | 0.22 | 0.23 | 0.24 | 0.41 | 0.41 | 0.46 |
| q24b | 0.40 | 0.28 | 0.43 | 0.23 | 0.22 | 0.19 | 0.41 | 0.41 | 0.43 |
| q25 | 0.38 | 0.36 | 0.32 | 0.26 | 0.21 | 0.21 | 0.49 | 0.48 | 0.48 |
| q26 | 0.26 | 0.10 | 0.08 | 0.08 | 0.07 | 0.07 | 0.21 | 0.20 | 0.22 |
| q27 | 0.34 | 0.30 | 0.32 | 0.18 | 0.11 | 0.12 | 0.76 | 0.77 | 0.77 |
| q28 | 10.36 | 7.52 | 7.96 | 7.97 | 7.70 | 8.25 | 0.97 | 0.93 | 0.93 |
| q29 | 0.31 | 0.32 | 0.32 | 0.23 | 0.38 | 0.21 | 0.55 | 0.56 | 0.55 |
| q30 | 0.28 | 0.07 | 0.07 | 0.08 | 0.08 | 0.08 | 0.12 | 0.11 | 0.11 |
| q31 | 0.58 | 0.49 | 0.51 | 0.32 | 0.25 | 0.25 | 0.78 | 0.78 | 0.78 |
| q32 | 0.05 | 0.05 | 0.07 | 0.05 | 0.05 | 0.07 | 0.06 | 0.07 | 0.06 |
| q33 | 0.22 | 0.18 | 0.25 | 0.12 | 0.12 | 0.15 | ERR | ERR | ERR |
| q34 | 0.38 | 0.37 | 0.38 | 0.29 | 0.24 | 0.24 | 0.40 | 0.40 | 0.40 |
| q35 | 0.32 | 0.27 | 0.27 | 0.15 | 0.20 | 0.17 | 0.35 | 0.35 | 0.35 |
| q36 | 0.41 | 0.42 | 0.39 | 0.21 | 0.14 | 0.14 | 0.29 | 0.29 | 0.30 |
| q37 | 0.22 | 0.07 | 0.08 | 0.06 | 0.06 | 0.06 | 0.04 | 0.04 | 0.04 |
| q38 | 0.38 | 0.34 | 0.34 | 0.19 | 0.22 | 0.22 | 1.58 | 1.57 | 1.58 |
| q39a | 0.99 | 0.97 | 1.11 | 0.98 | 0.99 | 1.15 | 0.16 | 0.15 | 0.16 |
| q39b | 0.97 | 0.94 | 1.09 | 0.96 | 0.97 | 1.12 | 0.14 | 0.14 | 0.14 |
| q40 | 0.32 | 0.11 | 0.12 | 0.08 | 0.06 | 0.06 | 0.11 | 0.10 | 0.12 |
| q41 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.03 | 0.04 | 0.04 | 0.04 |
| q42 | 0.12 | 0.12 | 0.12 | 0.08 | 0.06 | 0.06 | 0.05 | 0.05 | 0.05 |
| q43 | 0.22 | 0.22 | 0.21 | 0.13 | 0.08 | 0.08 | 0.23 | 0.23 | 0.22 |
| q44 | 3.45 | 1.87 | 1.88 | 1.78 | 1.79 | 1.82 | 0.34 | 0.32 | 0.35 |
| q45 | 0.29 | 0.10 | 0.09 | 0.09 | 0.09 | 0.08 | 0.09 | 0.09 | 0.09 |
| q46 | 0.44 | 0.43 | 0.44 | 0.25 | 0.15 | 0.16 | 0.53 | 0.53 | 0.53 |
| q47 | 1.54 | 1.54 | 1.61 | 0.90 | 0.63 | 0.64 | ERR | ERR | ERR |
| q48 | 0.35 | 0.31 | 0.31 | 0.19 | 0.12 | 0.12 | 0.52 | 0.52 | 0.52 |
| q49 | 0.74 | 0.27 | 0.36 | 0.20 | 0.16 | 0.26 | 0.52 | 0.50 | 0.50 |
| q50 | 0.72 | 0.22 | 0.31 | 0.14 | 0.22 | 0.22 | 0.58 | 0.58 | 0.59 |
| q51 | 1.21 | 1.14 | 1.15 | 0.61 | 0.36 | 0.35 | 0.95 | 0.78 | 0.79 |
| q52 | 0.15 | 0.12 | 0.12 | 0.08 | 0.06 | 0.06 | 0.06 | 0.06 | 0.06 |
| q53 | 0.19 | 0.19 | 0.19 | 0.12 | 0.08 | 0.08 | 0.22 | 0.22 | 0.21 |
| q54 | 0.28 | 0.19 | 0.22 | 0.12 | 0.11 | 0.15 | 0.32 | 0.32 | 0.31 |
| q55 | 0.12 | 0.12 | 0.12 | 0.08 | 0.05 | 0.05 | 0.04 | 0.04 | 0.05 |
| q56 | 0.24 | 0.19 | 0.20 | 0.13 | 0.11 | 0.12 | ERR | ERR | ERR |
| q57 | 0.69 | 0.64 | 0.60 | 0.43 | 0.39 | 0.41 | ERR | ERR | ERR |
| q58 | 0.14 | 0.14 | 0.14 | 0.11 | 0.11 | 0.11 | ERR | ERR | ERR |
| q59 | 0.76 | 0.79 | 0.68 | 0.48 | 0.38 | 0.34 | 0.76 | 0.70 | 0.73 |
| q60 | 0.20 | 0.21 | 0.23 | 0.15 | 0.12 | 0.14 | ERR | ERR | ERR |
| q61 | 0.05 | 0.05 | 0.15 | 0.05 | 0.05 | 0.17 | 0.03 | 0.03 | 0.06 |
| q62 | 0.69 | 0.11 | 0.11 | 0.08 | 0.05 | 0.06 | 0.13 | 0.12 | 0.12 |
| q63 | 0.20 | 0.19 | 0.19 | 0.12 | 0.08 | 0.08 | 0.22 | 0.22 | 0.22 |
| q64 | 1.49 | 0.92 | 1.36 | 0.64 | 0.54 | 0.82 | 0.34 | 0.30 | 0.34 |
| q65 | 1.07 | 1.09 | 1.07 | 0.63 | 0.38 | 0.51 | 0.69 | 0.67 | 0.66 |
| q66 | 0.63 | 0.19 | 0.37 | 0.14 | 0.13 | 0.30 | 0.47 | 0.31 | 0.30 |
| q67 | 4.57 | 4.38 | 4.42 | 2.65 | 1.80 | 1.75 | 44.95 | 44.72 | 45.26 |
| q68 | 0.59 | 0.36 | 0.36 | 0.23 | 0.15 | 0.14 | 0.54 | 0.53 | 0.54 |
| q69 | 0.19 | 0.17 | 0.11 | 0.12 | 0.16 | 0.13 | 0.32 | 0.30 | 0.30 |
| q70 | 0.48 | 0.47 | 0.47 | 0.26 | 0.20 | 0.20 | 0.45 | 0.43 | 0.44 |
| q71 | 0.63 | 0.43 | 0.44 | 0.36 | 0.32 | 0.32 | ERR | ERR | ERR |
| q72 | 1.32 | 0.81 | 1.39 | 0.70 | 0.51 | 0.57 | 2.30 | 2.17 | 2.45 |
| q73 | 0.25 | 0.24 | 0.24 | 0.15 | 0.11 | 0.11 | 0.35 | 0.35 | 0.35 |
| q74 | 0.95 | 0.99 | 0.93 | 0.59 | 0.53 | 0.51 | 1.19 | 1.16 | 1.15 |
| q75 | 3.23 | 3.19 | 3.26 | 3.21 | 3.27 | 3.41 | ERR | ERR | ERR |
| q76 | 0.49 | 0.23 | 0.34 | 0.16 | 0.12 | 0.27 | 0.35 | 0.34 | 0.34 |
| q77 | 0.62 | 0.28 | 0.31 | 0.15 | 0.13 | 0.19 | 0.39 | 0.38 | 0.37 |
| q78 | 2.63 | 2.57 | 2.61 | 1.17 | 0.63 | 0.64 | 1.68 | 1.61 | 1.73 |
| q79 | 0.32 | 0.32 | 0.38 | 0.19 | 0.12 | 0.14 | 0.51 | 0.51 | 0.55 |
| q80 | 0.59 | 0.53 | 0.56 | 0.32 | 0.25 | 0.25 | 0.61 | 0.61 | 0.59 |
| q81 | 0.43 | 0.11 | 0.12 | 0.08 | 0.08 | 0.11 | 0.18 | 0.16 | 0.15 |
| q82 | 0.10 | 0.10 | 0.11 | 0.08 | 0.07 | 0.08 | 0.06 | 0.06 | 0.06 |
| q83 | 0.15 | 0.07 | 0.07 | 0.06 | 0.07 | 0.07 | 0.10 | 0.10 | 0.09 |
| q84 | 0.27 | 0.12 | 0.12 | 0.12 | 0.04 | 0.04 | 0.05 | 0.05 | 0.05 |
| q85 | 0.41 | 0.23 | 0.24 | 0.15 | 0.13 | 0.13 | 0.20 | 0.19 | 0.19 |
| q86 | 0.08 | 0.08 | 0.08 | 0.06 | 0.05 | 0.05 | 0.07 | 0.07 | 0.07 |
| q87 | 0.41 | 0.34 | 0.36 | 0.20 | 0.23 | 0.22 | 1.62 | 1.61 | 1.64 |
| q88 | 9.29 | 8.28 | 8.52 | 8.34 | 8.66 | 8.73 | 1.53 | 1.52 | 1.52 |
| q89 | 0.22 | 0.22 | 0.22 | 0.14 | 0.10 | 0.10 | 0.25 | 0.25 | 0.25 |
| q90 | 0.68 | 0.30 | 0.32 | 0.30 | 0.32 | 0.35 | 0.12 | 0.12 | 0.12 |
| q91 | 0.12 | 0.05 | 0.07 | 0.06 | 0.06 | 0.08 | 0.06 | 0.06 | 0.06 |
| q92 | 0.07 | 0.07 | 0.07 | 0.05 | 0.05 | 0.05 | 0.04 | 0.04 | 0.04 |
| q93 | 0.78 | 0.73 | 0.32 | 0.40 | 0.27 | 0.20 | 0.48 | 0.48 | 0.21 |
| q94 | 0.37 | 0.12 | 0.13 | 0.09 | 0.08 | 0.08 | 0.16 | 0.17 | 0.16 |
| q95 | 0.36 | 0.36 | 0.36 | 0.43 | 0.29 | 0.31 | 12.23 | 17.41 | 17.42 |
| q96 | 0.13 | 0.13 | 0.13 | 0.08 | 0.05 | 0.05 | 0.19 | 0.19 | 0.19 |
| q97 | 0.35 | 0.36 | 0.37 | 0.17 | 0.13 | 0.12 | 0.56 | 0.56 | 0.57 |
| q98 | 0.35 | 0.35 | 0.35 | 0.31 | 0.28 | 0.29 | 0.19 | 0.19 | 0.19 |
| q99 | 0.25 | 0.22 | 0.21 | 0.16 | 0.12 | 0.12 | 0.20 | 0.20 | 0.20 |

Raw per-statement numbers for every rung and phase: [results/reports/2026-11-26-tpcds-sf100-ladder.csv](../results/reports/2026-11-26-tpcds-sf100-ladder.csv). Full JSONL records (every pass, digest, row count), the harness (tpcds_bench.py, ladder.sh, qsplit.py, compare.py) and the per-statement placement list are on the client at /opt/bench and in /mnt/flowbuild/agents/capy-jacob/tpcds-rerun on Research.

## Caveats
- **Databricks:** not run. Every warehouse create or start is refused with `DENY_NEW_AND_EXISTING_RESOURCES`, reason `INACTIVE` (dated 2026-08-27). The account needs reactivating.
- **ClickHouse layout:** ClickHouse is sorted by primary key on local disk, while Lakeserve reads unsorted Iceberg from S3. That favours ClickHouse cold, and on key-range filters.
- **Spot workers:** Lakeserve workers ran as Spot (same hardware) and are priced at on-demand. No interruptions.
- **Cold run order:** the cold pass is one in-order stream, not a per-statement cache wipe.
- **Precision:** the 4-worker and ClickHouse runs overlapped in time on the shared client (4 vCPU). Their statements are sequential within each engine and the client was mostly idle, but the client is not exclusive in that window. The 8 and 16 worker runs had the client to themselves.
