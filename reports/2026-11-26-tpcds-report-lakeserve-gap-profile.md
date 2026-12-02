# Lakeserve TPC-DS scale ladder, fuzzing and concurrency: report and gap profile (EMBB-113, 2026-11-26)

This report covers four records:
- [SF100 ladder](2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md)
- [SF1000 ladder](2026-11-26-tpcds-sf1000-ladder-lakeserve-clickhouse.md)
- [SF100 A/B of the coordinator fix](2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab.md) and [ladder on the fix](2026-11-26-tpcds-ladder-fix1-coordinator-builds.md)
- [Concurrency/BI and memory](2026-11-26-tpcds-concurrency-bi-lakeserve-clickhouse.md)

Its numbers come from the 2026-11-26 runs in [results/](../results/README.md). Databricks serverless was blocked throughout: the account is inactive, and every warehouse start is denied with `INACTIVE`. Snowflake was out of scope.

## Summary
- **Lakeserve at matched price.** With lakeserve#367, Lakeserve on 4 workers ($3.92/h) is level with or ahead of self-hosted ClickHouse on one m8gd.16xlarge ($3.69/h) on warm and fuzzed geomeans at both scale factors. It finishes the suites 4–5× faster. It still trails ClickHouse on cold geomean.

  | Lakeserve 4w vs ClickHouse | SF100 | SF1000 |
  |---|---|---|
  | warm geomean | 0.275 vs 0.321 s | 2.08 vs 2.17 s |
  | warm sum | 50 vs 204 s | 548 vs 2955 s |
  | cold geomean | 0.455 vs 0.331 s | 2.38 vs 2.24 s |

  Lakeserve reads Iceberg from S3, while ClickHouse reads local NVMe.
- **Scaling.** Lakeserve scales with workers: at SF1000 the warm geomean is 2.08 s on 4 workers, 1.18 s on 8 and 0.71 s on 16.
- **Concurrency at matched price.** Lakeserve sustains 1.8–1.9× ClickHouse's dashboard throughput: 23.6k against 13.5k QPH at SF100, and 2.7k against 1.4k at SF1000. Its memory stayed well inside limits, with no reclaims, cancellations or queueing.
- **One optimizer gap dominated the first SF1000 comparison.** Joins collected on the coordinator ran their build sides there, which made q28, q88, q61 and q44 coordinator-bound: 295 of the 551 s warm total at 16 workers. lakeserve#367 fixes it.
- **Correctness.** Lakeserve matches the DuckDB oracle on 507/515 SF100 answers and 300/309 SF1000 answers on main ca6462de. Every difference is a semantics case or a tie under LIMIT.

  Current main (e93bfb87) returns wrong SF1000 q23b answers. Bisection puts the cause in #364; the details are below.

  ClickHouse fails 9 statements on every seed and differs from the oracle on 17 at SF100.

## Protocol and its controls
- **Same data for every engine.** All engines read the same dsdgen data, either as Iceberg/S3 or as ClickHouse MergeTree. A separate client in the same AZ drove the runs, with concurrency 1 for the ladder.
- **Cold and warm.** Cold means every node restarted with its block cache and OS page cache dropped. Warm means repeated passes: 3 at SF100 (median), 2 at SF1000 (mean). Complete-result caches are off on both engines. Data caches and Lakeserve's join-build reuse stay on, which counts as subquery-level caching.
- **Fuzzing.** Four (SF100) or two (SF1000) further dsqgen parameter seeds, each run once, so no statement text repeats.
- **Correctness check.** Every answer is digested: rows sorted and numbers rounded to 6 significant digits. The digests are compared with DuckDB 2.0.1 over the same Parquet, run once per NULL ordering, on all parameter sets at both scale factors.
- **Build pinning.** Builds are identified by sha256, and every node had to report the expected sha before each run.
- **Worker-count guard.** It runs before and after each rung, after a Spot eviction was found mid-run. Three evictions were detected; the affected runs were discarded and rerun, or labelled.
- **Build changes are A/B tested.** I ran each build change against its exact base on the same cluster, then re-ran the statements that looked slower, alternating builds.

## Where Lakeserve leads
- **Large joins and anti-joins.** At SF1000 on 4 workers:

  | statement | Lakeserve | ClickHouse |
  |---|---|---|
  | q95 | 1.4 s | 609 s |
  | q14b | 28 s | 1498 s |
  | q67 | 51 s | 432 s |
  | q72 | 2.7 s | 24 s |
  | q38 | 3.7 s | 15 s |
  | q87 | 3.9 s | 15 s |
  | q18 | 1.0 s | 6.6 s |

  ClickHouse's join planning turns these into very large hash builds.
- **Totals.** The suite totals are dominated by these statements, which is why Lakeserve is 4–5× faster on sums while the geomeans are close.
- **Concurrency.** Throughput saturates at about 16 users on both engines. Beyond that Lakeserve's p95 stays 2–4× lower:

  | p95 at 64 users, SF100 | p95 |
  |---|---|
  | Lakeserve 16w | 4.6 s |
  | Lakeserve 4w | 18 s |
  | ClickHouse | 44 s |

## Gap profile (fix1 build, warm)
CPU figures are from `/proc/stat` on every node around one warm run, at SF1000 on 4 workers unless noted.

1. **Coordinator-bound union plans: q75 and q05.**
   - Times are flat across worker counts. At SF1000, q75 takes 57/55/58 s on 4/8/16 workers and q05 takes 19/19/19 s.
   - The coordinator saturates. During q75 it used 183 CPU-seconds in 48.7 s, which is 3.75 of its 4 cores. Each worker used 77–103 CPU-seconds, about 12% of its capacity. q05 is the same: 58 CPU-seconds on the coordinator in 17.2 s, about 20 on each worker.
   - EXPLAIN shows `Placement: fan_out(N), partial`. Each UNION branch runs as a stage and is gathered in `mode=union`. The union's aggregation, and q75's self-join of its 2001 and 2002 aggregates, then run on the coordinator. In q75 that is six branches reading 8–104 GB each.
   - **Fix direction:** repartition union branches by the aggregation keys across workers instead of gathering them. This is the same kind of fix as #367, for a different operator. Expected gain at 16 workers is about 70 s out of a 226 s warm total.
2. **Fixed by lakeserve#367: coordinator-collected join builds** (q28, q88, q61, q44, q90).

   | statement | before | after | ClickHouse |
   |---|---|---|---|
   | q28, SF1000, 16 workers | 122 s | 1.8 s | 8.5 s |
   | q88, SF1000, 16 workers | 92 s | 2.1 s | 13.5 s |

   At SF100 the coordinator had used 63 CPU-seconds against 1–5 per worker. The fix moves every input of a coordinator-side join into stages. It has been A/B tested at SF100 with identical answers and no repeatable regression.
3. **CPU efficiency on q78.**
   - 4 workers took 138 s, with every worker at 13.4 of 16 cores (about 1850 CPU-seconds each, 7400 in total). The coordinator used 8.
   - ClickHouse ran it in 20.6 s on 64 cores, which is at most about 1300 CPU-seconds, so Lakeserve spends about 5× the CPU.
   - The query scales: 39 s on 8 workers and 12 s on 16. The gap is per-row cost in the three sales/returns left anti-join aggregations, not placement.
   - It is worth profiling with perf on one worker.
4. **Latency-bound small statements: q22, q39a/b at SF100.**

   | statement, SF100 | Lakeserve | ClickHouse |
   |---|---|---|
   | q22 | 1.3–1.4 s | 0.30 s |
   | q39a/b | 0.9–1.0 s | 0.15–0.23 s |

   Lakeserve's times are flat at every worker count.
   - q22 used 8–9 CPU-seconds per worker in 1.3 s, about 40% of each worker; the coordinator used 0.1.
   - q39a used 3–4 CPU-seconds per worker in 0.9 s, about 25%.

   The cost is stage start-up and exchange latency on rollup and two-pass statistics plans, not compute.
5. **Cold reads from S3.**
   - Cold geomeans trail ClickHouse: 0.455 against 0.331 s at SF100, and 2.38 against 2.24 s at SF1000, at matched price.
   - Small statements pay first-read latency: q03 takes 1.20 s cold and 0.14 s warm.
   - ClickHouse reads local NVMe in primary-key order, which also makes small fact-filtered scans cheap for it: q03, q37, q82 and q92 at 0.07–0.16 s on SF1000, against 0.6–1.2 s for Lakeserve.
6. **q64 at SF1000:** 9.1 s on Lakeserve 4w against 0.8 s on ClickHouse. Not profiled.
7. **Concurrency tail.** At SF1000 with 32 users on 4 workers, q59 runs at a median 110 s, against 4.6 s alone. Every query is admitted at once and all share the CPU, so a heavy statement in the mix is stretched by 24×. Memory never came under pressure, so admission is not shedding load. A per-query CPU share or a concurrency limit would trade throughput for tail latency.

## Correctness findings
- **Regression on main: SF1000 q23b is wrong after #364.** ca6462de is correct on every run. e93bfb87, and e93bfb87 plus #367, return 1–97 rows where 97–100 are expected. The result varies by worker count and between runs. #366, the other commit in the range, changes the scoreboard only.
  - Turning off scan runtime filters (`runtime_filter_scan_wait_ms=0`, `enable_runtime_filters=false`) does not fix it.
  - Turning off DataFusion join dynamic-filter pushdown fixed it once in three tries. The likely cause is the fork's dynamic-filter remap (contrastdata/datafusion#124) or #364's history changes.
  - It is unresolved. A decision is pending: revert #364, have its author fix it, or root-cause it here.
- **Lakeserve semantics cases:**
  - q49: decimal-division precision moves rank ties.
  - q54: `CAST(x AS INT)` truncates in Spark-style engines and rounds in DuckDB.
- **Ties under LIMIT, not bugs:**
  - q65 at SF1000: all 100 rows are tied on NULL sort keys.
  - 23/q18 at SF1000: a ROLLUP subtotal row has the same sort key as a detail row whose address is all NULL.
- **ClickHouse 26.11 with SQL-standard settings.** These are reported as they are; no query was rewritten.
  - 9 statements fail on every seed:
    - q14a: a subquery needs an alias.
    - q33, q56, q60 and q71: alias resolution.
    - q47 and q57: window scoping.
    - q58: an ambiguous identifier.
    - q75: Variant(Decimal, Float64) in sum.
  - 17 statements differ from the oracle at SF100, and 16 at SF1000. Most of the differences come from decimal division truncating ratios to 2 decimals. q77 and q80 also lose their ROLLUP grand-total labels.

## Spend
The estimate is about $175 at on-demand list prices for every instance in this thread, against the $300 check-in and the $500 cap. The Spot workers were cheaper than that. This figure does not come from billing.

## Open items
- **Databricks** XL (and Medium/Large) serverless ladder: blocked until an account admin reactivates the account. The storage credential and the us-east-2 data copy are ready.
- **#364 q23b regression:** needs a decision.
- **lakeserve#367:** ready for review, with local fmt, clippy and tests passing. The repository runs no CI on PRs.
- **Next optimizer target:** union repartitioning for q75 and q05, then the q78 CPU profile.
