# sf1 on current Lakeserve main (e93bfb87) vs Snowflake Large: Lakeserve side complete, Snowflake stopped by its credit cap (2026-11-28)

Thread EMBB-113, stream "snowflake". **Status: partial.** Every Lakeserve run finished. Snowflake ran 3 of 5 timed rounds of heavy warm, then the account's resource monitor `BENCH_MONITOR` hit its credit quota and suspended `BENCH_L` (error 000629 mid-query, then 090073 on every later statement). Nothing else on Snowflake ran. The Snowflake comparison has to be rerun after the quota is raised.

## Question

The published comparison (README "vs Snowflake") used main10 (a86a86b5), which predates lakeserve#359 "Apply runtime filters to large build sides". On main10, Snowflake Large won h01 (10.63 s vs 11.97 s) and h02 (12.45 s vs 14.65 s). Does current origin/main win h01 and h02, and how do the standard and heavy suites compare now, warm and fuzzed (with more fuzz variants than before), with every answer matching?

## Builds

- **Lakeserve:** contrastdata/lakeserve origin/main `e93bfb877759d097da2a5b7d4b6f6ef04875f9f6` (#366 on top; includes #359 as ef015dd4 and #364). DataFusion fork branch `lakeserve` at `7473479b8c075b9ce8c0b378d31f4e580cc4ec98`, arrow-rs fork branch `lakeserve` at `7d1954ae4e063c12ce189c8600d9df315e6a89b2`. Profile fast-release, Rust 1.99.0, built on dev box i-00cb7ff9a2b3d9ad4 (m8gd.8xlarge). sha256 `6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932`, at `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-snowflake/main-e93bfb87/lakeserve`. All 5 nodes reported this sha256 before and after every run.
- **Snowflake:** 10.42.104, warehouse `BENCH_L` (Large, $24/h), `USE_CACHED_RESULT=FALSE`.
- **Comparison builds (earlier records):** main10 a86a86b5 (published), m12 31ba6a9a, rf4 (31ba6a9a + the #359 branch).

## Setup

- **Cluster:** own cluster `embb113-snowflake`, us-west-2, m8gd.large coordinator + 4× m8gd.4xlarge workers, on-demand, priced at $3.87/h (same shape and price as the published Large comparison). Fresh nodes: the SSD block cache started empty, so round 0 of the first suite is cold for Lakeserve.
- **Data:** sf1, Iceberg in Glue `lakeserve_sfbench` (read only) on S3 bucket lakeserve-bench-289473115160-usw2; Snowflake native tables `CONTRAST_BENCH.PUBLIC.SF1_*`.
- **Protocol:** the main10 strict protocol: `bench.py run --engines lakeserve,snowflake --runs 5`, both engines in parallel, 6 runs per query, first run shown in parentheses, median of runs 2–6. `LAKESERVE_REUSE=off`, i.e. `lakeserve.reuse.enabled=false`. Order: heavy warm, std warm, heavy fuzzed, std fuzzed, heavy fuzzed-extended, std fuzzed-extended.
- **Fuzzing:** bench.py defines 7 literal variants per query and a 6-round fuzzed run uses variants 0–5. This stream's copy of bench.py adds 5 variants per query (indices 7–11, same literal slots, values from the generator's domains) and a `--fuzz-offset` flag. The standard fuzzed runs use offset 0 (identical SQL to earlier records). The extended runs use offset 6 (variants 6–11, never run before). Together: 12 distinct variants per query, one timing each.
- **Driver:** Research (shared with other threads).

## Results: Lakeserve current main vs published main10 and Snowflake Large

### Heavy, warm (Snowflake: median of its 3 completed timed rounds this run)

| Query | main10 (published) | m12 | rf4 | **current main** | Snowflake Large now (n=3) | Snowflake Large, main10 run | current vs Snowflake now |
|---|---:|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 11.97 s | 11.66 s | 7.72 s | **6.71 s** (10.30) | 10.77 s (14.54) | 10.63 s | Lakeserve 1.60× |
| h02_remediation_age | 14.65 s | 10.88 s | 6.41 s | **5.37 s** (6.36) | 12.37 s (14.02) | 12.45 s | Lakeserve 2.31× |
| h03_top_cves_per_team | 7.69 s | 7.01 s | 6.99 s | 6.82 s (6.89) | 12.07 s (13.24) | 11.90 s | Lakeserve 1.77× |
| h04_weekly_churn | 19.84 s | 14.72 s | 14.73 s | **17.72 s** (16.82) | 25.66 s (26.25) | 25.32 s | Lakeserve 1.45× |
| h05_file_path_search | 5.75 s | 6.08 s | 6.00 s | 5.32 s (5.83) | 10.48 s (10.95) | 10.32 s | Lakeserve 1.97× |
| h06_account_exposure | 18.72 s | 19.75 s | 18.38 s | 15.29 s (15.58) | 35.00 s (36.70) | 34.92 s | Lakeserve 2.29× |
| h07_cube_two_weeks | 15.17 s | 10.75 s | 10.71 s | 10.08 s (10.00) | 34.88 s (36.23) | 33.18 s | Lakeserve 3.46× |
| h08_scanner_overlap | 4.26 s | 3.72 s | 3.66 s | 3.75 s (3.69) | 7.10 s (7.14) | 7.10 s | Lakeserve 1.89× |
| **Total** | **98.0 s** | 84.6 s | 74.6 s | **71.1 s** | **148.3 s** | 145.8 s | **Lakeserve 2.09×** |

Cost per run (total × price): current main $0.076, main10 $0.105, Snowflake now $0.989 (main10 run $0.972): Lakeserve 13× cheaper. Snowflake's 3-round medians are within 1–5% of its main10-run numbers per query (total +1.7%), so the Snowflake baseline has not drifted much.

### Standard, warm (Lakeserve only; Snowflake failed every statement)

| Query | main10 | m12 | **current main** | Snowflake Large, main10 run |
|---|---:|---:|---:|---:|
| q01 | 0.27 s | 0.28 s | 0.24 s (3.59) | 0.60 s |
| q02 | 1.66 s | 1.69 s | 1.52 s (1.90) | 1.89 s |
| q03 | 1.74 s | 1.69 s | 1.63 s (2.24) | 3.47 s |
| q04 | 2.86 s | 3.07 s | 2.69 s (2.88) | 4.15 s |
| q05 | 2.41 s | 2.57 s | 2.20 s (2.90) | 2.66 s |
| q06 | 6.58 s | 5.99 s | 5.53 s (5.57) | 11.97 s |
| q07 | 0.61 s | 0.62 s | 0.57 s (1.12) | 2.66 s |
| q08 | 2.94 s | 2.90 s | 2.55 s (3.42) | 5.62 s |
| q09 | 2.48 s | 2.41 s | 1.99 s (2.05) | 6.62 s |
| q10 | 2.36 s | 2.43 s | 2.14 s (2.37) | 5.90 s |
| q11 | 4.47 s | 3.58 s | 3.04 s (3.46) | 6.64 s |
| **Total** | **28.4 s** | 27.2 s | **24.1 s** | 52.2 s |

### Fuzzed, standard 6-round runs (variants 0–5), Lakeserve only

| Suite | main10 | m12 | rf4 | **current main** | Snowflake Large, main10 run |
|---|---:|---:|---:|---:|---:|
| Heavy fuzzed | 95.6 s | 85.7 s | 86.6 s | **84.8 s** | 169.2 s |
| Standard fuzzed | 27.0 s | 26.1 s | 26.1 s | **23.9 s** | 49.4 s |

Per query (median of rounds 2–6, first in parentheses): h01 23.35 (6.56), h02 8.01 (5.37), h03 6.05 (6.83), h04 14.02 (17.70), h05 5.84 (5.57), h06 10.74 (15.10), h07 10.26 (10.11), h08 6.48 (3.74); q01 0.58, q02 1.68, q03 1.97, q04 3.38, q05 2.32, q06 3.03, q07 0.64, q08 2.09, q09 2.12, q10 2.98, q11 3.13 s.

### Fuzzed over 12 variants (Lakeserve only; one timing per variant, variants 0–11)

| Query | median | min | max | Query | median | min | max |
|---|---:|---:|---:|---|---:|---:|---:|
| h01 | 7.23 s | 1.97 | 44.42 (v1) | q01 | 0.39 s | 0.25 | 0.84 |
| h02 | 6.66 s | 2.05 | 13.96 (v11) | q02 | 1.82 s | 1.55 | 2.00 |
| h03 | 5.57 s | 1.17 | 7.76 | q03 | 1.95 s | 1.72 | 2.18 |
| h04 | 16.53 s | 6.95 | 48.67 (v10) | q04 | 3.12 s | 1.89 | 3.91 |
| h05 | 5.71 s | 5.17 | 8.30 | q05 | 2.31 s | 1.28 | 5.80 |
| h06 | 10.62 s | 4.94 | 15.10 | q06 | 2.82 s | 1.24 | 18.32 (v8) |
| h07 | 10.11 s | 1.76 | 11.42 | q07 | 0.77 s | 0.27 | 1.24 |
| h08 | 8.83 s | 3.74 | 16.39 | q08 | 2.08 s | 1.65 | 2.97 |
| | | | | q09 | 2.06 s | 1.95 | 2.42 |
| | | | | q10 | 2.27 s | 1.39 | 7.16 |
| | | | | q11 | 3.23 s | 2.89 | 3.44 |

Suite total per variant index: heavy median 76.1 s (range 47.3–114.4), standard median 24.9 s (range 18.5–38.0). The extended run alone (medians of rounds 2–6 = variants 7–11): heavy 69.9 s, standard 23.2 s. The maxima are variants that select most of the data (h01 v1 `internet_exposed = FALSE`: build side over the runtime-filter budget, as in the rf4 record; q06 v8 `criticality >= 1` = all assets; h04 v10 three severities), not outliers on repeat.

## h01 and h02: EXPLAIN ANALYZE (unfuzzed, after the suites)

| | main10 (an-h01/h02-main10) | rf4 record | **current main** |
|---|---:|---:|---:|
| h01 probe shuffle (exchange 2) per worker | 893.8 M rows, 30.9 GB, no filter | 178.8 M rows, 6.2 GB | **172.4 M rows, 6.0 GB** |
| h01 runtime filter per owner | abandoned | 50.5 M keys, 64 MiB | 50.5 M keys, 67.1 MB, `filter_abandoned=0`, max 103.0 M |
| h01 wall time | 12.22 s | 7.13–7.26 s | 7.04 s (EXPLAIN ANALYZE) |
| h02 shuffle into the distinct aggregation (exchange 2) per worker | 413.0 M rows, 15.4 GB | – | **191.4 M rows, 7.2 GB** |
| h02 runtime filter per owner | not applied | kept (record) | 11.0 M keys, 16.8 MB, `filter_abandoned=0` |
| h02 wall time | 20.17 s | – | 5.95 s (EXPLAIN ANALYZE) |

- **h01:** the filter from asset_snapshots (51.3 M build rows per worker) cuts the findings probe by 81% against main10. The join then produces 141 M rows per worker (82% probe hit rate). What remains is distinct aggregation: the partial `count(DISTINCT asset_id), count(DISTINCT vuln_id)` aggregate spends 23–25 s of CPU per worker (about 1.5 s of wall time over 16 partitions) and ships about 840 MB of partial state per worker; the final aggregate takes 2.5–3.1 s CPU per worker. A first job scans part of asset_snapshots for join pruning, which is abandoned after 27 ms.
- **h02:** the runtime filter now reaches the findings scan below the (asset, CVE) aggregation, which halves the rows shuffled into it. The partial stage skips aggregation for 96% of rows (`skipped_aggregation_rows` ≈ 395 M per worker), so the final `count(DISTINCT snapshot_date)` per (asset, CVE) carries the cost: 28–33 s CPU per worker (about 1.8–2 s wall), on 40.4 M groups per worker.
- Current main is a little faster than rf4 on both (h01 6.71 vs 7.72 s, h02 5.37 vs 6.41 s warm medians), consistent with the smaller shuffle and changes merged since.

## Correctness

- Every Lakeserve answer for the rounds that also ran in the main10 records (warm round 0, fuzzed variants 0–5, both suites) is identical to main10's **Snowflake** answers and main10's Lakeserve answers for the same SQL (133 query-variant comparisons, 0 differences).
- Heavy warm round 0 (the only round answers are compared in a warm run): Lakeserve and this run's Snowflake match on all 8 queries.
- Extended variants 6–11 have **no cross-engine check yet**, because Snowflake could not run. Lakeserve returned no errors on any of them.
- Lakeserve: no errors and no timeouts in any run. Snowflake: 310 failed statements (000629 once, 090073 for the rest), all caused by the resource monitor; none is a query error.
- q23b (TPC-DS SF1000, #364) is not part of this suite.

## Regressions and anomalies

- **h04 warm is slower than m12/rf4:** 17.72 s here (3 extra single runs: 17.55, 17.61, 17.35 s) against 14.72 s on m12 and 14.73 s on rf4 (+20%), though still faster than main10's 19.84 s. h04 fuzzed (14.02 s) is also above m12's 11.61 s. Same cluster shape, but a different cluster instance, so a hardware or cache difference is not excluded; it needs an A/B of e93bfb87 against ef015dd4 on one cluster. EXPLAIN ANALYZE saved (h04-analyze.txt).
- Lakeserve's first run of q01 in the first standard run (3.59 s) is a cold read on fresh nodes.

## Spend (list price)

- Lakeserve cluster: 0.97 h × $3.87/h ≈ $3.8 (launched 23:22 UTC, terminated 00:20 UTC, verified).
- Snowflake: about 600 s of Large (heavy warm rounds 0–3) ≈ 1.3 credits ≈ $4.0.
- Dev box build share: about 10 min of m8gd.8xlarge ≈ $0.3.
- **Total ≈ $8.**

## Caveats

- Snowflake numbers this run are medians of 3 timed rounds, not 5, and only for heavy warm.
- Lakeserve's "now" numbers were measured while Snowflake was failing fast, so the driver host did less work than in a real parallel run. The engines share nothing but the driver.
- Fuzzed variants 7–11 are new to this stream; they are not in the published bench.py.

## Raw

`raw/2026-11-28-sf1-main-e93bfb87-<suite>-<run>.json` (bench.py results.json for heavy/std × warm/fuzz/fuzzx). Answers, logs and EXPLAIN ANALYZE output: `~/.capy/work/embb113/snowflake/` on Research (results/, logs/, explain/). Modified kit (bench.py with FUZZ_EXTRA and --fuzz-offset, cluster.sh with NAME-based tags): `~/.capy/work/embb113/snowflake/kit/`.
