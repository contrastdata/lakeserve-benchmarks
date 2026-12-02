# TPC-DS SF1000: Lakeserve 4/8/16 workers vs self-hosted ClickHouse, cold, warm and fuzzed (EMBB-113)

**Question.** At SF1000, how does Lakeserve on Iceberg/S3 scale over 4, 8 and 16 workers, and how does it compare with self-hosted ClickHouse at a matched hourly price? This is the second rung of the scale ladder after [SF100](2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md). Databricks is still blocked because the account is inactive, and Snowflake is out of scope.

## Builds
- **Lakeserve:** the same build as SF100. contrastdata/lakeserve main `ca6462de`, DataFusion fork `e3d73306`, arrow-rs fork `7d1954a`, profile `fast-release`, sha256 `045fc0f9…6a87` (tpcdsbench-bin/main13). This build does **not** include the coordinator fix in [lakeserve#367](https://github.com/contrastdata/lakeserve/pull/367). A ladder on that fix is running and will be recorded separately.
- **ClickHouse:** 26.11.2.4, with the same settings as SF100: `use_query_cache=0` plus the SQL-standard settings `join_use_nulls`, `union_default_mode=DISTINCT`, `aggregate_functions_null_for_empty`, `cast_keep_nullable` and `prefer_column_name_to_alias`.
- **Oracle:** DuckDB 2.0.1 on an i8g.4xlarge, over the same Parquet. It ran once with Spark's NULL order (the reference for Lakeserve) and once with NULLS LAST (the reference for ClickHouse), on all three parameter sets.

## Hardware and price (us-west-2, on-demand list)
These match SF100.
- **Lakeserve:** coordinator m8gd.xlarge plus m8gd.4xlarge workers, run as Spot but priced at on-demand: 4w = $3.92/h, 8w = $7.61/h, 16w = $15.0/h.
- **ClickHouse:** one m8gd.16xlarge at $3.69/h.
- **Client:** a separate m8gd.xlarge in the same AZ.

## Data
- **Source:** TPC-DS SF1000 from dsdgen, converted to ZSTD Parquet, 235 GB at s3://lakeserve-bench-289473115160-usw2/tpcds-bench/parquet/sf1000/. Row counts are in rowcounts.txt there.
- **Lakeserve:** Iceberg v2 in Glue `lakeserve_tpcds_bench_sf1000`, written by Spark 4.1.4 / Iceberg 1.12 CTAS, unpartitioned, 256 MB target files.
- **ClickHouse:** MergeTree `tpcds_sf1000` on local NVMe, ordered by each table's primary key, with merges finished before the run.

## Protocol
The protocol is the same as SF100, but trimmed to fit the budget:
- **Cold:** every node restarted, the block cache emptied and the OS page cache dropped, then one pass of the qualification set.
- **Warm:** **2** passes, reported as the mean of the 2.
- **Fuzz:** **2** other seeds (11 and 23), one pass each.
- **Caching:** complete-result reuse is off and data caches are on.
- **Load:** concurrency 1.
- **Timeout:** 1800 s per statement. None was hit; the slowest was ClickHouse q14b warm at 1498 s.

Each Lakeserve rung starts and ends with a check that the expected number of workers is running. The cluster shrank between rungs by terminating workers, in the order 16, then 8, then 4.

**Spot eviction.** The first 16-worker attempt lost one worker to a Spot eviction at 04:08 UTC, before its cold pass, so it ran on 15 workers. It is kept below as "15w (evicted)", and the 16-worker numbers come from a rerun on all 16.

## Results (seconds)
"Common" means the 94 qualification statements (188 fuzzed) that ClickHouse also answered.

| SF1000 | price/h | cold geo | cold sum | warm geo | warm sum | fuzz geo | fuzz sum |
|---|---|---|---|---|---|---|---|
| Lakeserve 4w | $3.92 | 2.779 | 826.0 | 2.456 | 814.9 | 2.488 | 1686.7 |
| Lakeserve 8w | $7.61 | 1.735 | 557.9 | 1.469 | 549.0 | 1.504 | 1132.9 |
| Lakeserve 16w | $15.0 | 1.259 | 464.7 | 1.014 | 467.2 | 1.058 | 956.0 |
| Lakeserve 15w (evicted) | $14.1 | 1.316 | 474.3 | 1.059 | 466.0 | 1.084 | 976.0 |
| ClickHouse m8gd.16xlarge | $3.69 | 2.240 | 2764.0 | 2.172 | 2954.9 | 2.246 | 6169.2 |

Over all 103 statements, Lakeserve has these warm geomean and warm sum:

| Lakeserve | warm geo | warm sum |
|---|---|---|
| 4w | 2.587 s | 934.2 s |
| 8w | 1.544 s | 638.4 s |
| 16w | 1.068 s | 550.9 s |

**Matched price (4w against ClickHouse).** ClickHouse leads on geomean: 2.17 s against 2.46 s warm, and 2.25 s against 2.49 s fuzzed. Lakeserve finishes the whole suite 3.6× faster: 815 s against 2955 s warm, and 1687 s against 6169 s fuzzed. Both totals are dominated by a few statements on each side.

**Scaling.** Going from 4 to 16 workers cuts the warm geomean by 59%, but the warm total by only 43%. The reason is that the four slowest Lakeserve statements do not scale at all (see the gaps below).

## Correctness
- **Lakeserve: 300 of 309 answers match the oracle,** identical or within 1e-4. The 9 that differ are q49, q54 and q65 on every seed:
  - **q49 and q54** are the same SQL-semantics cases as at SF100: rank ties under decimal division, and `CAST` to INT truncating where DuckDB rounds.
  - **q65 is a tie artifact, not a wrong answer.** At SF1000 all 100 returned rows have NULL in both ORDER BY keys, so `LIMIT 100` picks an arbitrary subset of a larger tie group. The rows outside the tie group are identical, and the q65 digest even changes between Lakeserve runs.
  - **23/q18 is also a tie artifact.** Its digest differs between the 15-worker run and the other runs. A rerun on 4 workers shows why: q18 uses ROLLUP and orders only by its four grouping columns. An item's subtotal row (item, NULL, NULL, NULL) has the same sort key as a detail row for a customer whose country, state and county are all NULL in the data. `LIMIT 100` cuts between those two rows. The 15-worker run kept the oracle's row and the other runs kept the other one. Every other difference is in the sixth significant digit.
  - No errors or timeouts.
- **ClickHouse: 238 of 309 answers match. 9 statements fail on every seed (27 errors).**
  - **Failing statements:**
    - q14a: a subquery needs an alias.
    - q33, q56, q60 and q71: an alias resolves to a column that is not aggregated.
    - q47 and q57: window scoping.
    - q58: an ambiguous identifier.
    - q75: Variant(Decimal, Float64) inside sum.
  - **Differing answers:** 44 answers differ, across q02 q05 q11 q12 q20 q31 q36 q49 q54 q59 q61 q65 q77 q78 q80 q98. Most come from decimal division truncating ratios to 2 decimals. q77 and q80 also lose their ROLLUP grand-total labels.

## Profile of the gaps
- **Coordinator-bound cross joins are now the whole story at the top of the list.**

  | statement | 4w | 8w | 16w | ClickHouse |
  |---|---|---|---|---|
  | q28 | 107 s | 108 s | 122 s | 8.5 s |
  | q88 | 88 s | 92 s | 92 s | 13.5 s |
  | q61 | 49 s | | 49 s | 5.3 s |
  | q44 | 33 s | | 33 s | 2.2 s |

  These are flat or worse as workers are added. Together they are 295 s of the 16-worker warm total of 551 s. This is the CrossJoin/CollectLeft build-side bug that [lakeserve#367](https://github.com/contrastdata/lakeserve/pull/367) fixes. At SF100 that fix took q28 from 7.4 s to 0.27 s and q88 from 8.2 s to 0.32 s, with identical answers.
- **q75 gets slower with more workers:** 55 s on 4 workers, 64 s on 16. It is the next thing to profile.
- **Scaling works elsewhere.** On 4, 8 and 16 workers:

  | statement | 4w | 8w | 16w |
  |---|---|---|---|
  | q78 | 139 s | 39 s | 16 s |
  | q67 | 51 s | 27 s | 14 s |
  | q14a | 41 s | 18 s | 11 s |
  | q04 | 23 s | 12 s | 7 s |

- **Where ClickHouse leads beyond the cross joins:** q39a/b (2.2 s vs 0.2 s), q64 (9.1 s vs 0.8 s), q92, q03, q37 and q82 (small fact-filtered scans, where ClickHouse reads local NVMe and uses its primary-key order).
- **Where Lakeserve leads at 4 workers:**

  | statement | Lakeserve 4w | ClickHouse |
  |---|---|---|
  | q95 | 1.4 s | 609 s |
  | q14b | 28 s | 1498 s |
  | q67 | 51 s | 432 s |
  | q72 | 2.7 s | 23.6 s |
  | q38 | 3.7 s | 15.2 s |
  | q87 | 3.9 s | 15.2 s |
  | q18 | 1.0 s | 6.6 s |

## Per statement
All configurations are in [results/reports/2026-11-26-tpcds-sf1000-ladder.csv](../results/reports/2026-11-26-tpcds-sf1000-ladder.csv). The CSV gives cold as a single pass, warm as the mean of 2 and fuzz as a single pass per seed, with ERR for failures. The run jsonl files (per-pass time, row count and result digest) are under `/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/runs-ec2/` on the Research host.

## Caveats
- **Fewer passes than SF100:** 2 warm passes and 2 fuzz seeds, so the warm figure is a mean of 2.
- **Spot capacity:** the workers are Spot instances. The membership guard now detects evictions, and every reported rung kept its workers throughout.
- **Uneven cold start:** ClickHouse's data is on local NVMe, while Lakeserve's cold pass reads from S3.
- **Fix not included:** the coordinator fix is not in this build. A ladder on the fix is running; see the follow-up record.
- **Cost:** costs are list-price estimates, not billing.
