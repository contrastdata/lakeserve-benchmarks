# TPC-DS SF100/SF1000 rerun: Databricks serverless SQL Medium / Large / XL (EMBB-113, 2026-11-29)

Thread: EMBB-113, stream "databricks". Runs: 2026-11-29 06:10–07:20 UTC. This record adds a second sample next to the published [2026-11-27 ladder](2026-11-27-tpcds-databricks-serverless-ladder.md). That record is unchanged.

## Question

If we rerun the published Databricks protocol exactly, on the same warehouses, data and statements, do we get the same numbers? This checks typical query (geomean over the 94 common statements), whole suite, cost per suite at $0.70/DBU, per-statement changes above 10%, and answers against the DuckDB oracle.

**Short answer.** Yes. Every warm and fuzz geomean is within ±5% of the published value, and every warm suite cost is within 3 cents. Large and XL reproduce within 1.5% on warm. Medium came out 4% *faster* at SF100 and 4% *slower* at SF1000. All answers are the same as the published run's, apart from the known LIMIT ties.

## Engine, warehouses and client

- **Workspace.** Databricks Premium workspace 7474658859887413 (`dbc-22758334-11f0`), AWS us-east-2, Unity Catalog.
- **Engine version.** `current_version()` returned dbsql_version **2026.46**, u_build_hash 977caddbb1f5c46019706353401a32b8cbbd0466 and r_build_hash f4d566620bd900e1856140b34f3a97cd992e1aac. This is the same build as the published run. Photon is always on in serverless.
- **Warehouses.** These are the same three warehouses as published, unchanged. Each is serverless PRO with 1 cluster (min = max = 1), a 5-minute auto-stop and spot policy COST_OPTIMIZED:
  - Medium: `tpcds-bench-M`, 4520a67fb34d9e6a, 24 DBU/h, $16.80/h.
  - Large: `tpcds-bench-L`, 5e24a5589795560d, 40 DBU/h, $28/h.
  - XL: `tpcds-bench-XL`, f93fa0af3d22f30e, 80 DBU/h, $56/h.
- **Client (changed, an improvement).** The client was a new m8g.large in **us-east-2a** (i-09fc1c40e213b4a69, Ubuntu 24.04 arm64, chrony on the Amazon time source). It ran `tpcds_bench.py` with databricks-sql-connector 4.10.0 and databricks-sdk 0.171.0, without pyarrow (the same versions as published), as OAuth M2M service principal `lakeserve-bench`. The published client was the Research host, outside us-east-2, which added about 80 ms per statement. Databricks does not say which AZ serverless compute runs in, so the client is in the same region, and same-AZ is not guaranteed. **Server-side times from query history are the primary statistic, as published.** They do not depend on where the client is. Client wall time is shown beside them; it is now 2–3% above server-side, against 4–6% before.
- **Concurrency.** The three warehouses ran at the same time, one ladder per warehouse: SF100, then SF1000, then an explicit stop. The published SF1000 runs were also concurrent; at SF100, Medium ran alone and Large and XL ran together. The warehouses are separate compute, and the client was almost idle (one statement in flight per warehouse).

## Data

- Managed Delta tables `tpcds_bench.sf100` and `tpcds_bench.sf1000` (storage `s3://lakeserve-bench-289473115160-use2/tpcds-bench/delta/`). They were built 2026-11-27 by plain CTAS from the same dsdgen Parquet the other engines read, with no clustering, followed by ANALYZE. Predictive optimization is disabled on the catalog.
- **Checked before the run.** There are 24 tables per schema. `information_schema.tables` shows them created 2026-11-27 05:29–05:31 (SF100) and 05:49–05:52 (SF1000), last altered 05:32 and 05:53 (the ANALYZE). Nothing has touched them since. `count(*)` matches `rowcounts.txt` for all 24 tables at both scales: 959,037,905 rows at SF100 and 6,347,386,005 at SF1000.

## Protocol (identical to `dbx-ladder.sh`)

- **Cold, first read from object storage.** Stop the warehouse, wait for STOPPED plus 30 s, start it, and wait for RUNNING. Then send one ping (`count(*)` on store_sales, answered from Delta metadata) and run one pass of the qualification parameters. A serverless start gets fresh compute with an empty local disk cache, so this pass reads its data from S3. Databricks has no "cold process over local disk" mode, because stopping the warehouse releases the compute and its disk cache. So only the S3-cold column exists for Databricks; compare it with Lakeserve's and ClickHouse-on-Iceberg's S3-cold numbers ([cold-fairness record](2026-11-28-tpcds-cold-fairness-nvme-cold.md)). **Verified from query history** (`read_remote_bytes`): each cold pass read **24–27 GB from S3 at SF100** and **202–273 GB at SF1000**. The rest of each cold pass (86–89% of the bytes it read) came from the disk cache, which that same pass had filled moments earlier.
- **Warm.** At SF100, 3 more passes, with each statement's median. At SF1000, 2 more passes, with the median of 2 (that is, the mean). The disk cache is as the earlier passes left it: 98–100% of warm bytes came from it.
- **Fuzz.** One pass of each other dsqgen seed, warm, with no statement repeated: seeds 11, 23, 37 and 59 at SF100, and 11 and 23 at SF1000.
- **Caches.** Every session ran `SET use_cached_result = false`. Query history shows `result_from_cache = false` for **all 4,017 timed statements** (824 per size at SF100 and 515 per size at SF1000), and every timed statement was found in history. The disk cache and Photon were left as shipped. `STATEMENT_TIMEOUT` was 900 s.
- **Statistic.** Server-side `total_time_ms` from query history (compile + queue + execute + fetch). Geomeans and sums are over the 94 statements that both Lakeserve and ClickHouse answer (q14a, q33, q47, q56, q57, q58, q60, q71 and q75 excluded, as published). All-103 numbers are given too.

## Results: server-side, 94 common statements

Values are new / published, with the change in brackets. "$ per suite" is the summed server time × the hourly price, the same definition as published.

### SF100

| | cold geo (s) | cold sum (s) | warm geo (s) | warm sum (s) | fuzz geo (s) | fuzz sum (s) | $ per warm suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| M | 1.646 / 1.723 (−4.5%) | 187.4 / 194.8 | 1.223 / 1.276 (−4.2%) | 136.8 / 143.7 (−4.8%) | 1.194 / 1.252 (−4.6%) | 538.4 / 565.3 | 0.64 / 0.67 |
| L | 1.590 / 1.601 (−0.7%) | 177.4 / 178.5 | 1.194 / 1.205 (−1.0%) | 132.6 / 133.0 (−0.3%) | 1.117 / 1.151 (−3.0%) | 501.2 / 517.5 | 1.03 / 1.03 |
| XL | 1.594 / 1.641 (−2.9%) | 176.3 / 178.9 | 1.126 / 1.143 (−1.5%) | 123.9 / 125.5 (−1.2%) | 1.081 / 1.103 (−2.0%) | 482.1 / 493.7 | 1.93 / 1.95 |

- **Client wall time, geo (cold / warm / fuzz):** M 1.709 / 1.277 / 1.247; L 1.656 / 1.249 / 1.175; XL 1.653 / 1.181 / 1.132 s.
- **All 103 statements, server-side, geo / sum:**
  - M: cold 1.691 / 211.0, warm 1.270 / 155.9, fuzz 1.240 / 611.9 s.
  - L: cold 1.634 / 199.5, warm 1.238 / 150.6, fuzz 1.160 / 569.1 s.
  - XL: cold 1.645 / 199.3, warm 1.169 / 140.8, fuzz 1.122 / 547.2 s.
- **Slowest warm statements (s):**
  - M: q64 6.91, q22 6.68, q67 5.30, q14a 4.78, q14b 4.12.
  - L: q64 7.69, q22 6.32, q14a 4.76, q14b 4.04, q67 3.80.
  - XL: q64 7.00, q22 6.22, q14a 4.34, q14b 3.72, q04 2.82.

### SF1000

| | cold geo (s) | cold sum (s) | warm geo (s) | warm sum (s) | fuzz geo (s) | fuzz sum (s) | $ per warm suite |
|---|--:|--:|--:|--:|--:|--:|--:|
| M | 4.089 / 3.912 (+4.5%) | 523.3 / 498.8 | 3.431 / 3.306 (+3.8%) | 449.6 / 439.1 (+2.4%) | 3.487 / 3.330 (+4.7%) | 926.8 / 891.7 | 2.10 / 2.05 |
| L | 3.215 / 3.040 (+5.7%) | 394.9 / 374.9 | 2.438 / 2.417 (+0.8%) | 303.3 / 301.2 (+0.7%) | 2.440 / 2.436 (+0.2%) | 614.6 / 611.9 | 2.36 / 2.34 |
| XL | 2.759 / 2.868 (−3.8%) | 329.7 / 341.4 | 2.037 / 2.042 (−0.2%) | 243.1 / 241.7 (+0.6%) | 2.007 / 2.004 (+0.1%) | 476.4 / 475.5 | 3.78 / 3.76 |

- **$ per cold suite:** M 2.44 / 2.33, L 3.07 / 2.92, XL 5.13 / 5.31.
- **$ per fuzz phase (188 statements):** M 4.33 / 4.16, L 4.78 / 4.76, XL 7.41 / 7.40.
- **Client wall time, geo (cold / warm / fuzz):** M 4.203 / 3.535 / 3.591; L 3.311 / 2.513 / 2.517; XL 2.848 / 2.108 / 2.076 s. The published client figures for warm were M 3.440, L 2.517 and XL 2.133 s.
- **All 103 statements, server-side, geo / sum:**
  - M: cold 4.190 / 578.7, warm 3.548 / 500.3, fuzz 3.597 / 1026.7 s.
  - L: cold 3.279 / 440.0, warm 2.516 / 338.7, fuzz 2.510 / 682.4 s.
  - XL: cold 2.826 / 366.7, warm 2.095 / 270.7, fuzz 2.067 / 532.0 s.
- **Slowest warm statements (s):**
  - M: q67 40.3, q23b 19.7, q64 17.5, q22 17.2, q23a 17.1, q04 15.9.
  - L: q67 24.9, q22 16.4, q23b 12.5, q64 11.9, q23a 9.7.
  - XL: q22 16.6, q67 13.7, q64 9.5, q23b 9.0, q14a 6.5.
- **Scaling** is as published. Warm geo improves 1.41× from Medium to Large and 1.20× from Large to XL. q22 does not get faster with warehouse size.

## Per-statement changes against the published run (server-side, more than 10%)

The full list is in [results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv](../results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv) (595 rows). Most changes are on sub-second statements, or on the single-sample cold and fuzz passes. Only the warm phase uses a median.

| Warm, 94 statements | more than 10% faster | more than 10% slower | of those, moved ≥ 0.5 s |
|---|--:|--:|---|
| SF100 M | 11 | 1 | q64 7.68 → 6.91 s (−10%) |
| SF100 L | 10 | 9 | q67 4.38 → 3.80 s (−13%) |
| SF100 XL | 11 | 5 | none |
| SF1000 M | 0 | 16 | q42 1.94 → 2.68 (+38%), q03 1.84 → 2.37 (+29%), q43 1.99 → 2.54 (+28%), q09 3.44 → 4.36 (+27%), q44 2.93 → 3.60 (+23%), q06 2.67 → 3.26 (+22%), q70 4.21 → 4.98 (+18%), q07 4.44 → 5.09 (+15%), and 2 more |
| SF1000 L | 1 | 7 | q22 14.5 → 16.4 s (+13%) |
| SF1000 XL | 3 | 6 | q50 4.17 → 5.68 s (+36%) |

On the single-sample cold passes, 27–39 statements per size moved by more than 10% in either direction. The 94-statement totals stay within ±6%.

**SF1000 Medium is about 4% slower in every phase.** I looked at query history for the slowed warm statements. Compile time is unchanged (33.8 s against 34.9 s summed over the warm pass), and the total task (CPU) time is unchanged too (18,173 s against 18,113 s, +0.3%). Only execution wall time grew: q42, for example, went from 1.77 to 2.51 s. So the same work ran with less effective parallelism on this start of the Medium warehouse. That points to variance in the serverless capacity Databricks allocated, not to a change in plans or data. It is an inference, since Databricks does not expose the executor count. Large and XL at SF1000, and all sizes at SF100, show no such shift.

## Correctness

Every kept answer (the first result of each statement and seed) was checked against the DuckDB 2.0.1 oracle `res/duckdb_sp` with `compare.py`: exact match, or a relative tolerance of 1e-4. Digests were also compared across passes, and every answer was compared with the published run's.

- **SF100, all three sizes: 507 of 515 match** (503 identical, 4 within 1e-4).
  - The 8 that differ are q49 (all 5 seeds) and q54 (qual, 11 and 37), the known oracle-semantics cases. Databricks' answers there are byte-identical to Lakeserve's.
  - All 515 answers are byte-identical to the published run's, on every size.
  - No statement's answer changed between passes.
- **SF1000, all three sizes: 299 of 309 match** (293 identical, 6 within 1e-4). The 10 that differ fall into three groups:
  - q49 and q54 on all 3 seeds: the known semantics cases, identical to Lakeserve's answers.
  - q65 on all 3 seeds: `ORDER BY s_store_name, i_item_desc LIMIT 100` cuts through rows that tie on both keys, so the answer also changes between passes (seen on qual for every size).
  - q18 for seed 23: the rollup NULL-key tie under LIMIT 100 described in the published record.
  - Medium now keeps the same q18 row as Large and XL. In the published run Medium matched the oracle there (300/309), so Medium's count drops by one on a tie. Against the published answers, Medium is 305/309 identical (q65 ×3 and q18/23), and Large and XL are 306/309 (q65 ×3).
- **q23b matches the oracle at SF1000 on every size.** This is the statement Lakeserve answers wrongly at SF1000 because of lakeserve#364. That failure is pre-existing and Lakeserve-only; it does not apply to Databricks.
- **No errors and no timeouts** in any of the 4,017 timed statements.

## Spend

The service principal cannot read `system.billing.usage`: `INSUFFICIENT_PERMISSIONS: … does not have USE SCHEMA on Schema 'system.billing'`. DBUs are therefore estimated as each warehouse's RUNNING time × its DBU rate, which is how serverless bills (per second while running). The RUNNING time is measured from the ladder logs and API state polls.

| Warehouse | Running time | DBU | $ at $0.70/DBU |
|---|--:|--:|--:|
| M (includes the 0.4-minute pre-run data check) | 68.3 min | 27.3 | 19.13 |
| L (includes 3.3 min idle, see below) | 56.2 min | 37.5 | 26.25 |
| XL (includes 3.9 min idle, see below) | 50.0 min | 66.6 | 46.62 |
| **Databricks total** | | **131.4** | **92.00** |
| Client m8g.large, us-east-2, about 1.3 h at $0.0898/h | | | about 0.12 |
| **Stream total (list price)** | | | **about 92.1** (budget $125) |

The published ladder cost about $117, but that included both data loads, a Small warehouse start and 5-minute auto-stop tails. This rerun stopped each warehouse explicitly, so there was no auto-stop tail.

## Anomalies

- **A warehouse stop request was ignored twice.** On L at 06:32:46, after its SF100 fuzz pass, and on XL at 06:57:53, after its SF1000 run, the stop call went through but the warehouse stayed RUNNING. Re-issuing the stop (06:36:01 and 07:01:49) stopped each within 5 s. Both times the stop had been sent within a second of the last statement finishing. The other four stops, sent in the same way, worked. Cost: about 7.4 idle DBU, or $5.20 (included above). Timing is unaffected: L's SF1000 cold pass still began from a STOPPED → fresh start. The published runs relied on the 5-minute auto-stop at the end, so the same thing would have gone unnoticed there. A monitor (`stopwatch.sh`) re-sent the stop for M and L at the end; both reached STOPPED.
- **SF1000 Medium ran about 4% slower** (see above).

## Final state

All three warehouses were confirmed **STOPPED** at 07:20 UTC (`GET /api/2.0/sql/warehouses/{id}`). The client instance was terminated after this record was written (see the stream's instances.txt). Victor's warehouses were not touched.

## Caveats

- **Region and data layout.** As published: us-east-2, Delta tables without clustering, while the Lakeserve and ClickHouse numbers come from us-west-2.
- **Samples.** Each cold and fuzz value is a single sample. This rerun is the second sample, and the two agree within ±6% on every 94-statement total.
- **Client wall time.** It is not comparable with the published client column, because the client moved from Research to us-east-2.

## Raw data

- Per-statement numbers: [results/reports/2026-11-29-tpcds-databricks-rerun.csv](../results/reports/2026-11-29-tpcds-databricks-rerun.csv). Columns: sf, size, phase, seed, q, client_s, server_s, n, pub_server_s, pub_client_s. Warm values are medians.
- Phase summaries: [results/reports/2026-11-29-tpcds-databricks-rerun-summary.csv](../results/reports/2026-11-29-tpcds-databricks-rerun-summary.csv). Per-statement changes above 10%: [results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv](../results/reports/2026-11-29-tpcds-databricks-rerun-deltas.csv).
- Everything else is in `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-databricks/dbx-rerun-2026-11-29.tgz` (100 MB): bench jsonl, query history with metrics, every kept answer, logs and the scripts (`dbx-ladder.sh` copy, `run-size.sh`, `ana.py`, `stopwatch.sh`).
