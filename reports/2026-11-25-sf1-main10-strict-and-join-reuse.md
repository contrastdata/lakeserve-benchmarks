# sf1 Snowflake Large vs Lakeserve main10 (origin/main a86a86b5) on 4× m8gd.4xlarge, strict and join-build-reuse modes (2026-11-25)

Thread EMBB-104, at Victor's request. **Questions:**
1. Does current origin/main (#328–#340, which fix18 lacked) already close the h01/h02 count(DISTINCT) gap to Snowflake?
2. How does Lakeserve compare when only row reuse (whole results and plan parts) is off, and cross-query reuse of hash-join build tables stays on?

## Setup

- **Lakeserve:** cluster "sfbench" (us-west-2), m8gd.large coordinator and 4× m8gd.4xlarge workers, priced at $3.87/h. Same cluster and data as [the fix18 warm record](2026-11-25-sf1-warm-large-vs-4x4xl-fix18.md). The nodes switched to main10 right before this run, so every process restarted.
- **Snowflake:** warehouse `BENCH_L` (Large, Snowflake 10.42.104), $24/h, `USE_CACHED_RESULT=FALSE`.
- **Dataset:** sf1 (`CONTRAST_BENCH.PUBLIC.SF1_*`; `glue.lakeserve_sfbench.*`).
- **Protocol:** `bench.py run --runs 5 [--fuzz] [--suite queries-heavy]`: each query runs 6 times, the first run in parentheses and the median over runs 2–6. In strict runs both engines run in parallel.
- **Reuse modes:**
  - **strict** is `LAKESERVE_REUSE=off`, i.e. `lakeserve.reuse.enabled=false`. Nothing is reused across queries, as in every earlier sf1 record.
  - **joins reuse** is `LAKESERVE_REUSE=joins`, i.e. `lakeserve.reuse.rows=false` and `lakeserve.reuse.subplans=false`. Join-build reuse (adaptive) and pruning-key reuse stay on. Snowflake has no equivalent, so this mode favours Lakeserve. These runs are Lakeserve only, compared against the Snowflake numbers of the strict run of the same suite and protocol. They ran after the strict runs on the same servers. The strict runs store nothing, but a joins run can take builds that an earlier joins run kept.
- Page, metadata, SSD and cardinality-history caches stay warm on Lakeserve, and the warehouse disk cache stays warm on Snowflake.
- Run order: heavy warm, std warm (strict), heavy and std warm (joins), heavy and std fuzzed (strict), heavy and std fuzzed (joins).

## Builds

- **Lakeserve main10:** contrastdata/lakeserve origin/main `a86a86b5` (#340, on top of #328–#334). DataFusion fork `70af10d5214957fd6a673ea5fceb9bac642cc26f`, arrow-rs fork `7d1954ae4e063c12ce189c8600d9df315e6a89b2`. fast-release profile, built on an Ubuntu 24.04 m8gd.8xlarge with Rust 1.99.0. sha256 `283242604d53490753d3c4249f0b0cbed9df9c98934b2b36b4b5ebbc821362b1`, at `s3://lakeserve-bench-289473115160-usw2/tmp/sfbench-bin/main10/lakeserve`.
- **Correction to earlier records:** fix18 is `fa7de428` (#327) plus #334 only. It lacks #328–#333 and #340, not just #333 and #340 as the earlier records say.

## Summary

| Suite | main10 strict | main10 joins reuse | fix18 strict (earlier) | Snowflake Large |
|---|---:|---:|---:|---:|
| Standard, warm | 28.4 s | 28.5 s | 28.3 s | 52.2 s |
| Heavy, warm | 98.0 s | 98.8 s | 96.0 s | 145.8 s |
| Standard, fuzzed | 27.0 s | 26.5 s | 27.9 s | 49.4 s |
| Heavy, fuzzed | 95.6 s | 94.9 s | 96.2 s | 169.2 s |

All answers match in every run (strict and joins, against Snowflake), with no errors or timeouts.

- **Question 1:** main10 is within noise of fix18 on every query (heavy-suite noise is 5–10%). Warm h01 (11.97 s vs Snowflake 10.63 s) and h02 (14.65 s vs 12.45 s) still lose. None of #328–#340 touches distinct aggregation.
- **Question 2:** join-build reuse changes totals by 2% or less. It did run. After all four joins runs, each worker's Prometheus counters showed:
  - `lakeserve_reuse_hits_total` 94–97, `misses_total` 79–82, `stored_total` 30–33;
  - `saved_seconds_total` about 4.5 s;
  - 12 entries holding 2.0 MB;
  - `declined_size_total` 0.

  The coordinator showed all zeros, because it builds no joins. Only small recurring builds are kept. The large builds of these queries are never offered, so the expensive work (the scans, h01's 4B × 1.3B join, the distinct aggregations) runs every time anyway. The visible gains are small queries: q01 fuzzed 0.45 to 0.27 s, q07 warm 0.61 to 0.48 s.

## Caveats

- The joins runs reuse the Snowflake numbers of the matching strict run and did not run beside Snowflake.
- Fuzzed rounds use the same deterministic variants as earlier fuzzed records. Medians over them mix variants, which is why fuzzed h01 is 26.6 s here against 12 s warm.
- The driver host (Research) was shared with other threads' builds and benchmarks.
- To read the worker counters, the workers were temporarily given the security group that opens 9464 to the driver host. This was removed after reading.

## Results

**Heavy, warm (unfuzzed)** (strict run finished 2026-11-25T04:15:55+00:00, joins run finished 2026-11-25T04:31:10+00:00): median of 5 timed rounds, first run in parentheses for main10.

| Query | main10 strict | main10 joins reuse | fix18 strict (earlier) | Snowflake Large | Strict vs Snowflake | Answers |
|---|---:|---:|---:|---:|---|---|
| h01_exposure_history_wide | 11.97 s (12.58) | 12.06 s (12.06) | 11.30 s | 10.63 s (14.99) | Snowflake 1.13x | match |
| h02_remediation_age | 14.65 s (15.26) | 14.14 s (14.11) | 14.24 s | 12.45 s (12.98) | Snowflake 1.18x | match |
| h03_top_cves_per_team | 7.69 s (7.81) | 7.88 s (7.40) | 7.46 s | 11.90 s (12.60) | Lakeserve 1.55x | match |
| h04_weekly_churn | 19.84 s (19.51) | 20.03 s (19.53) | 19.64 s | 25.32 s (25.62) | Lakeserve 1.28x | match |
| h05_file_path_search | 5.75 s (5.77) | 5.77 s (5.62) | 5.93 s | 10.32 s (10.75) | Lakeserve 1.80x | match |
| h06_account_exposure | 18.72 s (27.69) | 18.93 s (18.60) | 18.28 s | 34.92 s (35.84) | Lakeserve 1.86x | match |
| h07_cube_two_weeks | 15.17 s (14.49) | 15.60 s (15.53) | 14.87 s | 33.18 s (33.78) | Lakeserve 2.19x | match |
| h08_scanner_overlap | 4.26 s (4.30) | 4.36 s (4.19) | 4.30 s | 7.10 s (7.63) | Lakeserve 1.67x | match |
| **Total** | **98.0 s** | **98.8 s** | **96.0 s** | **145.8 s** | | |

Cost: main10 strict $0.105, Snowflake $0.972.

**Standard, warm (unfuzzed)** (strict run finished 2026-11-25T04:21:15+00:00, joins run finished 2026-11-25T04:34:03+00:00): median of 5 timed rounds, first run in parentheses for main10.

| Query | main10 strict | main10 joins reuse | fix18 strict (earlier) | Snowflake Large | Strict vs Snowflake | Answers |
|---|---:|---:|---:|---:|---|---|
| q01_filter_one_cve | 0.27 s (0.68) | 0.28 s (0.29) | 0.28 s | 0.60 s (1.20) | Lakeserve 2.20x | match |
| q02_filter_many_columns | 1.66 s (1.81) | 1.65 s (1.71) | 1.71 s | 1.89 s (2.24) | Lakeserve 1.14x | match |
| q03_filter_text_search | 1.74 s (2.19) | 1.72 s (1.77) | 1.72 s | 3.47 s (4.18) | Lakeserve 2.00x | match |
| q04_filter_ranges | 2.86 s (2.96) | 2.91 s (2.99) | 2.96 s | 4.15 s (4.65) | Lakeserve 1.45x | match |
| q05_join_basic | 2.41 s (2.63) | 2.38 s (2.55) | 2.41 s | 2.66 s (3.52) | Lakeserve 1.10x | match |
| q06_join_weekly_trend_dedup | 6.58 s (6.71) | 6.84 s (6.99) | 6.62 s | 11.97 s (11.81) | Lakeserve 1.82x | match |
| q07_four_joins_kev | 0.61 s (0.82) | 0.48 s (0.69) | 0.66 s | 2.66 s (2.92) | Lakeserve 4.38x | match |
| q08_six_joins_compliance | 2.94 s (3.47) | 2.78 s (3.08) | 2.90 s | 5.62 s (5.93) | Lakeserve 1.91x | match |
| q09_snapshot_on_snapshot | 2.48 s (2.48) | 2.44 s (2.52) | 2.44 s | 6.62 s (7.30) | Lakeserve 2.67x | match |
| q10_history_join_history | 2.36 s (2.86) | 2.36 s (2.46) | 2.37 s | 5.90 s (5.79) | Lakeserve 2.50x | match |
| q11_rollup_cube | 4.47 s (4.92) | 4.60 s (4.50) | 4.27 s | 6.64 s (6.89) | Lakeserve 1.48x | match |
| **Total** | **28.4 s** | **28.5 s** | **28.3 s** | **52.2 s** | | |

Cost: main10 strict $0.030, Snowflake $0.348.

**Heavy, fuzzed** (strict run finished 2026-11-25T04:49:17+00:00, joins run finished 2026-11-25T05:04:18+00:00): median of 5 timed rounds, first run in parentheses for main10.

| Query | main10 strict | main10 joins reuse | fix18 strict (earlier) | Snowflake Large | Strict vs Snowflake | Answers |
|---|---:|---:|---:|---:|---|---|
| h01_exposure_history_wide | 26.60 s (11.88) | 26.27 s (12.19) | 26.28 s | 52.45 s (12.45) | Lakeserve 1.97x | match |
| h02_remediation_age | 8.67 s (14.61) | 8.48 s (15.10) | 9.22 s | 13.82 s (13.78) | Lakeserve 1.59x | match |
| h03_top_cves_per_team | 6.71 s (7.65) | 6.76 s (7.84) | 6.60 s | 10.98 s (12.66) | Lakeserve 1.64x | match |
| h04_weekly_churn | 15.18 s (20.23) | 14.93 s (19.80) | 14.99 s | 19.77 s (26.33) | Lakeserve 1.30x | match |
| h05_file_path_search | 6.18 s (5.86) | 6.02 s (6.01) | 6.28 s | 11.75 s (11.00) | Lakeserve 1.90x | match |
| h06_account_exposure | 11.75 s (18.55) | 11.39 s (18.50) | 11.52 s | 19.20 s (35.26) | Lakeserve 1.63x | match |
| h07_cube_two_weeks | 13.52 s (15.35) | 13.90 s (14.07) | 14.21 s | 30.54 s (34.00) | Lakeserve 2.26x | match |
| h08_scanner_overlap | 7.04 s (4.17) | 7.17 s (4.18) | 7.09 s | 10.65 s (7.59) | Lakeserve 1.51x | match |
| **Total** | **95.6 s** | **94.9 s** | **96.2 s** | **169.2 s** | | |

Cost: main10 strict $0.103, Snowflake $1.128.

**Standard, fuzzed** (strict run finished 2026-11-25T04:54:43+00:00, joins run finished 2026-11-25T05:07:20+00:00): median of 5 timed rounds, first run in parentheses for main10.

| Query | main10 strict | main10 joins reuse | fix18 strict (earlier) | Snowflake Large | Strict vs Snowflake | Answers |
|---|---:|---:|---:|---:|---|---|
| q01_filter_one_cve | 0.45 s (0.40) | 0.27 s (0.28) | 0.46 s | 0.63 s (0.61) | Lakeserve 1.41x | match |
| q02_filter_many_columns | 1.71 s (1.90) | 1.67 s (1.85) | 1.75 s | 2.03 s (2.51) | Lakeserve 1.18x | match |
| q03_filter_text_search | 2.04 s (2.01) | 2.00 s (2.26) | 2.05 s | 3.87 s (3.71) | Lakeserve 1.90x | match |
| q04_filter_ranges | 3.56 s (3.04) | 3.50 s (3.18) | 3.61 s | 4.79 s (4.41) | Lakeserve 1.34x | match |
| q05_join_basic | 2.32 s (2.52) | 2.25 s (2.57) | 2.35 s | 2.38 s (3.09) | Lakeserve 1.03x | match |
| q06_join_weekly_trend_dedup | 3.96 s (6.44) | 3.75 s (7.91) | 4.47 s | 7.20 s (11.71) | Lakeserve 1.82x | match |
| q07_four_joins_kev | 0.67 s (0.95) | 0.75 s (0.70) | 0.67 s | 2.45 s (2.83) | Lakeserve 3.68x | match |
| q08_six_joins_compliance | 2.30 s (3.07) | 2.29 s (3.31) | 2.23 s | 3.90 s (6.14) | Lakeserve 1.69x | match |
| q09_snapshot_on_snapshot | 2.47 s (2.41) | 2.48 s (2.38) | 2.42 s | 7.06 s (6.70) | Lakeserve 2.86x | match |
| q10_history_join_history | 3.08 s (2.45) | 3.15 s (2.46) | 3.22 s | 8.55 s (5.90) | Lakeserve 2.78x | match |
| q11_rollup_cube | 4.48 s (4.81) | 4.39 s (4.90) | 4.69 s | 6.58 s (6.82) | Lakeserve 1.47x | match |
| **Total** | **27.0 s** | **26.5 s** | **27.9 s** | **49.4 s** | | |

Cost: main10 strict $0.029, Snowflake $0.330.

