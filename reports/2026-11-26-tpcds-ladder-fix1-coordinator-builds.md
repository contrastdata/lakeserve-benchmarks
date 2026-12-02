# TPC-DS SF100 and SF1000 ladder on the coordinator-build fix (lakeserve#367), 4/8/16 workers (EMBB-113)

**Question:** with lakeserve#367 applied, how does Lakeserve compare with its earlier main build and with ClickHouse on the same ladder?

**Context:** lakeserve#367 cuts the build sides of collected joins into stages. This record follows the [SF100](2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md) and [SF1000](2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md) ladders on main ca6462de, and the [SF100 A/B](2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab.md). The ClickHouse numbers are the runs from those records, because ClickHouse did not change.

## Build
- **Lakeserve fix1:** contrastdata/lakeserve `e93bfb87` (main with #364 and #366) plus `2bb9d68d` (branch `capy/stage-coordinator-builds`, lakeserve#367).
  - Built with the forks pinned at e93bfb87 and profile `fast-release`.
  - Binary sha256 `a94baa28…7c57bae`, stored at tpcdsbench-bin/fix1.
  - Every node reported this sha before each rung.
- **Baseline:** main13, which is `ca6462de`, from the earlier records.

## Hardware, data, protocol
These match the earlier records:
- **Cluster:** coordinator m8gd.xlarge plus m8gd.4xlarge Spot workers, priced on-demand: 4w $3.92/h, 8w $7.61/h, 16w $15.0/h.
- **Data:** Iceberg in Glue `lakeserve_tpcds_bench_sf100` and `_sf1000`.
- **SF100 passes:** cold, then 3 warm passes (median), then 4 fuzz seeds.
- **SF1000 passes:** cold, then 2 warm passes (mean), then 2 fuzz seeds, with an 1800 s timeout.
- **Caching:** result reuse off.
- **Sequence:** 4w, then grow to 8w, then grow to 16w. At each size SF1000 ran before SF100.
- **Membership:** a guard checks the worker count before and after each rung.

The first 4-worker SF1000 rung lost 2 Spot workers at 09:48 and 09:51 UTC, during its fuzz phase. The guard flagged it, and I discarded that rung (`fix1-w4` in the run files). It was rerun at 13:04–14:02 as `fix1-w4r`, after the 4-worker BI run had warmed the caches, and its cold pass restarts and wipes them. SF100 at 4 workers ran last, at 14:02.

## Results (seconds; 94 statements both engines answer, 188 fuzzed at SF1000, 376 at SF100)

| SF1000 | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|---|---|---|---|---|---|
| fix1 4w | 2.381 | 567.0 | 2.081 | 548.1 | 2.138 | 1136.5 |
| fix1 8w | 1.404 | 285.0 | 1.182 | 266.9 | 1.195 | 553.5 |
| fix1 16w | 0.948 | 173.9 | 0.706 | 150.8 | 0.752 | 315.1 |
| main13 4w | 2.779 | 826.0 | 2.456 | 814.9 | 2.488 | 1686.7 |
| main13 16w | 1.259 | 464.7 | 1.014 | 467.2 | 1.058 | 956.0 |
| ClickHouse m8gd.16xlarge | 2.240 | 2764.0 | 2.172 | 2954.9 | 2.246 | 6169.2 |

| SF100 | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|---|---|---|---|---|---|
| fix1 4w | 0.455 | 69.3 | 0.275 | 50.1 | 0.291 | 210.2 |
| fix1 8w | 0.324 | 48.8 | 0.192 | 32.5 | 0.207 | 139.4 |
| fix1 16w | 0.299 | 48.4 | 0.151 | 24.2 | 0.166 | 107.3 |
| main13 4w | 0.495 | 91.6 | 0.301 | 66.5 | 0.321 | 287.3 |
| ClickHouse | 0.331 | 191.8 | 0.321 | 203.7 | 0.327 | 892.3 |

**Matched price (fix1 4w against ClickHouse):**
- **SF1000:** Lakeserve is now slightly ahead on warm geomean (2.08 against 2.17 s) and fuzz geomean (2.14 against 2.25 s). It runs the suite 5.4× faster (548 against 2955 s warm). ClickHouse still leads the SF1000 cold geomean (2.24 against 2.38 s), because ClickHouse reads local NVMe.
- **SF100:** Lakeserve leads warm (0.275 against 0.321 s) and fuzzed (0.291 against 0.327 s). ClickHouse leads cold (0.331 against 0.455 s).

**Statements the fix targets:**

| SF1000 warm | main13 4w | fix1 4w | main13 16w | fix1 16w | ClickHouse |
|---|---|---|---|---|---|
| q28 | 107 s | 6.7 s | 122 s | 1.75 s | 8.5 s |
| q88 | 88 s | 7.3 s | 92 s | 2.05 s | 13.5 s |
| q61 | 49 s | 3.2 s | 49 s | 0.68 s | 5.3 s |
| q44 | 33 s | 2.3 s | 33 s | 0.47 s | 2.2 s |

These now scale with the worker count. At SF100 and 16 workers, the worst single statement compared with main13 is 1.03×.

## Correctness
- **SF100:** every answer from fix1 at 4, 8 and 16 workers has the same digest as main13, which was checked against the DuckDB oracle (507/515 matching; q49 and q54 differ because of SQL semantics).
- **SF1000 q23b is wrong, on every seed and every worker count.** Row counts per run:

  | run | qual | seed 11 | seed 23 |
  |---|---|---|---|
  | 4w | 100 (wrong set) | 9 | 97 |
  | 8w | 100 (wrong set) | 1 | 4 |
  | 16w | 88 | 1 | 1 |
  | correct | 100 | 100 | 97 |

  - **Bisected to #364, not lakeserve#367.** On one 16-worker cluster, I alternated builds with 2 passes each. main13 (`ca6462de`) was correct every time. main14 (`e93bfb87`, without the fix) was as wrong as fix1. The only commits between those two builds are #364 (`5425c9cb`, "Apply small collected joins' runtime filters in the producers' scans") and #366 (scoreboard only).
  - **The answer varies between runs:** qual returned 100, 88 and 81 rows across passes.
  - **Runtime-filter settings don't fix it.** With `lakeserve.distributed.runtime_filter_scan_wait_ms=0`, and again with `lakeserve.distributed.enable_runtime_filters=false`, q23b is still wrong. With `datafusion.optimizer.enable_join_dynamic_filter_pushdown=false`, one of three seeds came out right once.
  - **Likely cause, not proven:** the fork's dynamic-filter remap that #364 brought in (contrastdata/datafusion#124), or #364's history changes. I have not root-caused it.
  - **Reported** on lakeserve#367.
- **SF1000 q65 and 23/q18** differ only inside groups of tied rows, as in the SF1000 record.
- **Errors:** none, apart from the discarded rung. **Timeouts:** none.

## Remaining gaps (fix1)
- **q75 and q05 stay flat at every worker count.**

  | SF1000 warm | 4w | 8w | 16w |
  |---|---|---|---|
  | q75 | 56.8 s | 55.2 s | 57.5 s |
  | q05 | 18.8 s | 19.4 s | 19.4 s |

  At SF100 they are flat at 3.1–3.3 s and 1.3–1.4 s. EXPLAIN shows `Placement: fan_out(N), partial`: each branch of the UNION runs as a stage gathered in `mode=union`. The union, its aggregation and (in q75) the self-join of the 2001 and 2002 aggregates then run on the coordinator. At SF1000 q75 gathers six branches that read 8–104 GB each. This is the next coordinator bottleneck: repartitioning union output across workers instead of gathering it would remove it.
- **q22, q39a and q39b are latency-bound at SF100:** flat at 0.9–1.4 s, against 0.15–0.30 s on ClickHouse.
- **q78 at 4 workers takes 140 s** (16 s at 16 workers). This is memory pressure at 4 workers, not yet profiled.
- **Small fact-filtered scans** (q03, q37, q82, q92) and **q64** stay faster on ClickHouse, which reads local NVMe in primary-key order.

## Files
- **Per statement:** [results/reports/2026-11-26-tpcds-fix1-ladder.csv](../results/reports/2026-11-26-tpcds-fix1-ladder.csv) has warm as a median (mean of 2 at SF1000), cold and fuzz as single passes, and row counts.
- **Run files:** every pass's time, rows and digest, in `results/statements/2026-11-26-lakeserve-sf{100,1000}-fix1-*.csv` ([results](../results/statements/)).
- **q23 bisection:** [results/statements/2026-11-26-lakeserve-sf1000-q23chk.csv](../results/statements/2026-11-26-lakeserve-sf1000-q23chk.csv) (raw records: `2026-11-26-lakeserve-sf1000-q23chk.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv)).

## Caveats
- **Build mix:** fix1 contains #364 as well as the fix, and its SF1000 q23b answers are wrong. The q23b times count in the geomeans but do not measure a correct answer (31 s at 4w, 8.9 s at 16w).
- **Cache state:** the 4-worker SF1000 rerun followed a BI run. Its cold pass still restarts every node and wipes its caches.
- **Spot:** workers are Spot instances; evictions were detected, and the affected rung was discarded.
