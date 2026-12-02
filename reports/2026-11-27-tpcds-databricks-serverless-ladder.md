# TPC-DS SF100/SF1000 ladder: Databricks serverless SQL (Medium / Large / XL)

Thread: EMBB-113 ("Rerun Lakeserve on TPC-DS"). Status: **complete** (2026-11-27 21:05 UTC). Sections were added as each warehouse size and scale factor finished; numbers written earlier were not edited afterwards.

## Question

How does Databricks serverless SQL, at Medium, Large and XL, compare on the same TPC-DS statements, parameters, data and protocol as the recorded Lakeserve and ClickHouse runs ([fix1 ladder](2026-11-26-tpcds-ladder-fix1-coordinator-builds.md), [SF100 ladder](2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md), [SF1000 ladder](2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md))?

## Engine and hardware

- **Workspace.** Databricks Premium account 4b6ffa1d-062e-4ac9-b9e8-69518602e1ff, workspace 7474658859887413 (`dbc-22758334-11f0`), AWS us-east-2. Unity Catalog metastore `metastore_aws_us_east_2`.
- **Engine version.** `current_version()` returned dbsql_version 2026.46 (u_build_hash 977caddb). Photon is on, as serverless always is.
- **Warehouses.** These are serverless PRO warehouses, each with 1 cluster (min = max = 1) and a 5-minute auto-stop:
  - Medium: `tpcds-bench-M`, 4520a67fb34d9e6a, 24 DBU/h.
  - Large: `tpcds-bench-L`, 5e24a5589795560d, 40 DBU/h.
  - XL: `tpcds-bench-XL`, f93fa0af3d22f30e, 80 DBU/h.
- **Price used.** Serverless SQL list price of $0.70/DBU, which gives M $16.80/h, L $28/h and XL $56/h. For reference, the earlier runs priced Lakeserve 4× m8gd.4xlarge at $3.92/h, 16× at $15.0/h, and ClickHouse m8gd.16xlarge at $3.69/h.
- **Client.** `tpcds_bench.py` ran on the Research host with databricks-sql-connector 4.10.0 (no pyarrow), authenticating as OAuth M2M service principal `lakeserve-bench`. The client is not in us-east-2, so client wall time includes about 80 ms of network and polling per statement. The main comparison statistic is therefore the **server-side** `total_time_ms` from query history (compile + queue + execute + fetch). Client wall time is shown beside it.

## Data

- **Source.** The same dsdgen Parquet files the Lakeserve and ClickHouse runs read, copied to `s3://lakeserve-bench-289473115160-use2/tpcds-bench/parquet/sf{100,1000}/`. The SF1000 copy is 970 objects and 251.4 GB, done server-side on 2026-11-27, with every key and size verified against the us-west-2 source.
- **Tables.** Managed Delta tables in `tpcds_bench.sf100` and `tpcds_bench.sf1000` (catalog storage `s3://lakeserve-bench-289473115160-use2/tpcds-bench/delta/`). Each was built with a plain `CREATE OR REPLACE TABLE … AS SELECT * FROM parquet.\`…\``, with no partitioning or liquid clustering, so the physical row order is the same as the files the other engines read. After loading, `ANALYZE TABLE … COMPUTE STATISTICS FOR ALL COLUMNS` ran on all 24 tables. Predictive optimization is disabled on the catalog, so no background OPTIMIZE or ANALYZE runs between passes.
- **Row counts.** All 24 tables match `rowcounts.txt` at both scale factors.
- **Load times.** SF100 took 3.0 min on Medium. SF1000 took 5.0 min on Large: 3.5 min of CTAS and 1.3 min of ANALYZE.

## Protocol and cache settings

This is the same protocol as `ladder.sh`, implemented in `dbx-ladder.sh`:

- **Cold.** Stop the warehouse, wait for STOPPED plus 30 s, start it and wait for RUNNING. Then send one ping (a `count(*)`, answered from Delta metadata) and run one pass of the qualification parameters. Serverless starts on fresh compute, so the local disk cache begins empty. Query history confirms this: on Medium at SF100 the cold pass read 89% of its bytes from the disk cache and 11% (about 23 GB, roughly the dataset) from S3, and the cache share comes from statements later in the pass reusing data that earlier ones fetched. This matches the other engines' cold pass, which runs after a cache wipe.
- **Warm.** Three more passes of the same statements at SF100, two at SF1000. Each statement's warm time is the median.
- **Fuzz.** One pass each of the other dsqgen seeds, with caches warm and no statement repeated: seeds 11, 23, 37 and 59 at SF100, and 11 and 23 at SF1000.
- **Caches.** The result cache is off: `SET use_cached_result = false` on every session, and query history shows `result_from_cache = false` for every timed statement. The Databricks disk cache (local SSD) and Photon are left as shipped. The statement timeout is 900 s.
- **Load.** Only one ladder runs per warehouse at a time. Large and XL ran at the same time on separate warehouses; they share only the client host.

## Correctness

Every kept answer is compared with the DuckDB oracle (`res/duckdb_sp`) by `dbx_an.py`, using exact match or a relative tolerance of 1e-4. The digests of every pass are also compared with each other, to catch answers that drift between passes.

## Results

### SF100, Medium (2026-11-27 05:33–05:58 UTC)

- **Answers.** 507 of 515 match the oracle (503 identical, 4 within 1e-4). The other 8 are q49 and q54 on every seed. Those are the known oracle-semantics differences recorded for Lakeserve, and Databricks' answers there are byte-identical to Lakeserve's. There are no errors, no timeouts and no drift between passes.

| SF100, 94 statements both Lakeserve and ClickHouse answer | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|---|---|---|---|---|---|
| Databricks M, server-side | 1.723 | 194.8 | 1.276 | 143.7 | 1.252 | 565.3 |
| Databricks M, client wall | 1.808 | 202.5 | 1.347 | 150.1 | 1.326 | 591.8 |
| Lakeserve fix1 4w (recorded) | 0.455 | 69.3 | 0.275 | 50.1 | 0.291 | 210.2 |
| Lakeserve fix1 16w (recorded) | 0.299 | 48.4 | 0.151 | 24.2 | 0.166 | 107.3 |
| ClickHouse m8gd.16xlarge (recorded) | 0.331 | 191.8 | 0.321 | 203.7 | 0.327 | 892.3 |

- **All 103 statements, server-side:** cold geo 1.776 s, sum 220.2 s; warm geo 1.323 s, sum 163.4 s; fuzz geo 1.299 s, sum 641.7 s (412 statements).
- **Slowest warm statements (server-side / client, s):** q64 7.68/7.87, q22 7.23/7.39, q67 5.67/5.82, q14a 5.15/5.32, q14b 4.42/4.51, q75 3.43/3.47, q23b 3.26/3.31, q23a 3.15/3.28, q04 3.15/3.20, q24b 3.09/3.14.
- **Run cost.** 25 min of runtime plus 5 min of auto-stop idle is about 12 DBU, or $8.40 at list price.
- **Per-query numbers:** [results/reports/2026-11-27-tpcds-databricks-sf100-M.csv](../results/reports/2026-11-27-tpcds-databricks-sf100-M.csv). Columns are phase, seed, statement, client and server seconds, and number of runs; warm values are medians of 3.

### SF100, Large and XL (2026-11-27 06:00–06:23 UTC, run at the same time on separate warehouses)

- **Answers.** Same outcome as Medium on both sizes: 507 of 515 match the oracle, and the 8 that differ are q49 and q54 on every seed, identical to Lakeserve's answers. There are no errors, no timeouts and no drift between passes. `result_from_cache` is false on every statement. The cold pass read 88–89% from the disk cache it had warmed itself and about 23 GB from S3, the same pattern as Medium.

| SF100, 94 common statements, server-side | $/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|---|---|---|---|---|---|---|
| Databricks M | 16.80 | 1.723 | 194.8 | 1.276 | 143.7 | 1.252 | 565.3 |
| Databricks L | 28.00 | 1.601 | 178.5 | 1.205 | 133.0 | 1.151 | 517.5 |
| Databricks XL | 56.00 | 1.641 | 178.9 | 1.143 | 125.5 | 1.103 | 493.7 |
| Lakeserve fix1 4w (recorded) | 3.92 | 0.455 | 69.3 | 0.275 | 50.1 | 0.291 | 210.2 |
| Lakeserve fix1 16w (recorded) | 15.0 | 0.299 | 48.4 | 0.151 | 24.2 | 0.166 | 107.3 |
| ClickHouse m8gd.16xlarge (recorded) | 3.69 | 0.331 | 191.8 | 0.321 | 203.7 | 0.327 | 892.3 |

- **Client wall time, 94 statements:**
  - L: cold 1.686, warm 1.279, fuzz 1.224 s geo.
  - XL: cold 1.723, warm 1.217, fuzz 1.175 s geo.
- **All 103 statements, server-side:**
  - L: cold geo 1.652 s, sum 202.0 s; warm 1.250 s, sum 151.1 s; fuzz 1.194 s, sum 586.6 s.
  - XL: cold 1.686 s, sum 201.2 s; warm 1.186 s, sum 142.7 s; fuzz 1.144 s, sum 559.5 s.
- **Scaling.** At SF100, Databricks barely changes with warehouse size: Medium to XL is 4.7× the price for 10% less warm geomean. Most statements are bound by per-statement latency (compile and scheduling at about 0.2–0.3 s, then 0.5–1.5 s of execution on data already in the disk cache), not by compute.
- **Slowest warm statements (server-side, s):**
  - L: q64 7.34, q22 6.24, q14a 4.48, q67 4.38, q14b 3.84.
  - XL: q64 7.05, q22 6.32, q14a 4.30, q14b 3.74, q75 2.83.
  - q64 and q22 do not speed up with size. q67 does (5.67 s on M, 2.66 s on XL).
- **Run cost.** L: 23 min of runtime plus 5 min of idle, about $13.10. XL: 22 min plus 5 min, about $25.20.
- **Per-query numbers:** [results/reports/2026-11-27-tpcds-databricks-sf100-L.csv](../results/reports/2026-11-27-tpcds-databricks-sf100-L.csv) and [results/reports/2026-11-27-tpcds-databricks-sf100-XL.csv](../results/reports/2026-11-27-tpcds-databricks-sf100-XL.csv).

### SF1000, Medium / Large / XL (2026-11-27 20:16–21:01 UTC, run at the same time on separate warehouses)

This used the same reduced SF1000 protocol as the Lakeserve and ClickHouse runs: one cold pass, two warm passes (each statement's time is the median of 2) and fuzz seeds 11 and 23.

- **Answers.** Lakeserve scored 300 of 309 on the same data with the same exceptions (q49/q54 semantics, q65 tie).
  - **Medium** matches the oracle on 300 of 309 answers (293 identical, 7 within 1e-4). The other 9 are q49 and q54, the known semantics differences, and q65 on every seed. q65 also changes between passes on every size, because `ORDER BY s_store_name, i_item_desc LIMIT 100` cuts through rows that tie on both keys.
  - **Large and XL** match on 299. They also differ on q18 for seed 23. I checked this directly: `rollup(i_item_id, ca_country, …)` produces two rows for item AAAAAAAAAABKAAAA with identical sort keys (`NULL, NULL, NULL`). One is the item-level total; the other is the country-level group for addresses whose `ca_country` is NULL, which applies to 3% of addresses. `LIMIT 100` cuts between them, and Large and XL kept the other one. Both are valid answers.
  - **q23b** matches the oracle on every size. It is the statement where Lakeserve fix1 returned wrong answers at SF1000 because of lakeserve#364.
  - There are no errors or timeouts, and `result_from_cache` is false on every statement.
- **Cold passes** read 86–89% of their bytes from the disk cache filled earlier in the same pass, and about 250–270 GB from S3.

| SF1000, 94 common statements, server-side | $/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum | $ per warm suite |
|---|---|---|---|---|---|---|---|---|
| Databricks M | 16.80 | 3.912 | 498.8 | 3.306 | 439.1 | 3.330 | 891.7 | 2.05 |
| Databricks L | 28.00 | 3.040 | 374.9 | 2.417 | 301.2 | 2.436 | 611.9 | 2.34 |
| Databricks XL | 56.00 | 2.868 | 341.4 | 2.042 | 241.7 | 2.004 | 475.5 | 3.76 |
| Lakeserve fix1 4w (recorded) | 3.92 | 2.381 | 567.0 | 2.081 | 548.1 | 2.138 | 1136.5 | 0.60 |
| Lakeserve fix1 8w (recorded) | 7.61 | 1.404 | 285.0 | 1.182 | 266.9 | 1.195 | 553.5 | 0.56 |
| Lakeserve fix1 16w (recorded) | 15.0 | 0.948 | 173.9 | 0.706 | 150.8 | 0.752 | 315.1 | 0.63 |
| ClickHouse m8gd.16xlarge (recorded) | 3.69 | 2.240 | 2764.0 | 2.172 | 2954.9 | 2.246 | 6169.2 | 3.03 |

"$ per warm suite" is warm sum × hourly price. Lakeserve fix1's q23b times are included even though its SF1000 q23b answers were wrong.

- **Client wall time, 94 statements, warm geo:** M 3.440, L 2.517, XL 2.133 s.
- **All 103 statements, server-side:**
  - M: cold geo 4.010 s, sum 551.7 s; warm 3.434 s, sum 490.2 s; fuzz 3.459 s, sum 997.0 s.
  - L: cold 3.116 s, sum 419.0 s; warm 2.491 s, sum 335.4 s; fuzz 2.509 s, sum 679.8 s.
  - XL: cold 2.946 s, sum 384.3 s; warm 2.095 s, sum 269.0 s; fuzz 2.059 s, sum 529.7 s.
- **Scaling.** Warm geo improves 1.37× from Medium to Large and only 1.18× from Large to XL. The warm sum falls 439 → 301 → 242 s, but XL costs 3.3× Medium for 1.8× the throughput.
- **Slowest warm statements (server-side, s):**
  - M: q67 41.7, q23b 19.8, q22 18.7, q64 18.5, q23a 16.4, q04 14.4, q78 12.1, q75 10.8.
  - L: q67 26.7, q22 14.5, q23b 12.7, q64 12.3, q23a 9.6.
  - XL: q22 16.6, q67 13.4, q64 9.5, q23b 8.7, q14a 6.6.
  - q22 (a rollup over inventory) does not get faster with warehouse size.
- **Run cost.** M: 44 min of runtime, 5 min of idle and a 2-minute q18 check, about $15.50. L: 31.5 + 5 min, about $17. XL: 26 + 5 min, about $29.
- **Per-query numbers:** [results/reports/2026-11-27-tpcds-databricks-sf1000-M.csv](../results/reports/2026-11-27-tpcds-databricks-sf1000-M.csv), [results/reports/2026-11-27-tpcds-databricks-sf1000-L.csv](../results/reports/2026-11-27-tpcds-databricks-sf1000-L.csv) and [results/reports/2026-11-27-tpcds-databricks-sf1000-XL.csv](../results/reports/2026-11-27-tpcds-databricks-sf1000-XL.csv).

## Summary (added 2026-11-27 21:05 UTC)

- **SF100.** Databricks is latency-bound at every size: warm geo is 1.14–1.28 s, against 0.275 s for Lakeserve 4w and 0.321 s for ClickHouse. Each statement has a floor of about 0.2–0.3 s of compile and scheduling, and moving up a warehouse size barely helps.
- **SF1000.** Databricks XL warm geo (2.04 s) is close to Lakeserve 4w (2.08 s) and ClickHouse (2.17 s), at 14× and 15× their hourly price. On warm-suite cost, Lakeserve at every worker count costs $0.56–0.63 per suite against $2.05–3.76 for Databricks. Lakeserve 16w ($15/h) beats Databricks XL ($56/h) on every column: warm geo 0.71 against 2.04 s, warm sum 151 against 242 s.
- **Cold.** On cold runs Databricks XL comes close to Lakeserve 4w (2.87 against 2.38 s geo). Both read from S3, so the gap there is smaller than on warm runs.
- **Answers.** Databricks matches the oracle as well as Lakeserve does. Its only differences are q49/q54 semantics and LIMIT ties in q65 and q18.
- **Total spend for the Databricks part.** About $117 of serverless SQL, estimated at list price. That covers the three SF100 ladders, the three SF1000 ladders, both loads, a one-off Small warehouse start and the q18 check. On top of that, about $5.50 of S3 cross-region transfer for the SF1000 and SF100 copies. The managed Delta tables and the Parquet copy in us-east-2 add about 530 GB of S3 storage, roughly $12 a month while they are kept.

## Cost per run (added 2026-11-27 22:30 UTC)

Each figure is the phase's summed time over the 94 common statements multiplied by the hourly price, so it assumes billing only while queries run. The fuzz phase covers 376 statements at SF100 and 188 at SF1000. The figures are derived from the tables above; no new measurements were taken.

| SF1000, $ per run | $/h | cold | warm | fuzz |
|---|---|---|---|---|
| Databricks M | 16.80 | 2.33 | 2.05 | 4.16 |
| Databricks L | 28.00 | 2.92 | 2.34 | 4.76 |
| Databricks XL | 56.00 | 5.31 | 3.76 | 7.40 |
| Lakeserve fix1 4w | 3.92 | 0.62 | 0.60 | 1.24 |
| Lakeserve fix1 8w | 7.61 | 0.60 | 0.56 | 1.17 |
| Lakeserve fix1 16w | 15.0 | 0.72 | 0.63 | 1.31 |
| ClickHouse m8gd.16xlarge | 3.69 | 2.83 | 3.03 | 6.32 |

| SF100, $ per warm run | $/h | warm |
|---|---|---|
| Databricks M / L / XL | 16.80 / 28 / 56 | 0.67 / 1.03 / 1.95 |
| Lakeserve fix1 4w / 8w / 16w | 3.92 / 7.61 / 15.0 | 0.055 / 0.069 / 0.10 |
| ClickHouse | 3.69 | 0.21 |

**Utilization.** Serverless bills only while running (plus the 5-minute auto-stop tail). The Lakeserve and ClickHouse clusters above are priced as if always on. At SF1000, Lakeserve 4w is cheaper per warm run than Databricks M whenever it is busy more than 29% of the time: $0.60 per run at full use, against $2.05. Lakeserve 16w is cheaper than Databricks XL above 17% busy.

## Caveats

- **Region.** Databricks ran in us-east-2. The Lakeserve and ClickHouse numbers come from us-west-2 runs on 2026-11-26, in another account and on different hardware. The data files are the same.
- **Table layout.** No layout tuning (clustering, Z-order) was applied, to keep the data layout the same as the other engines. A tuned Databricks deployment could prune more on date-filtered statements.
- **Dimension sizes.** At SF100 most statements spend a few hundred milliseconds in compile and scheduling (q01: 227 ms compile out of 868 ms total), which puts a floor under the geomean that the other engines do not have.
