# sf1 Snowflake Large vs Lakeserve fix18 on 4× m8gd.4xlarge, warm against warm (unfuzzed), standard and heavy (2026-11-25)

Thread EMBB-104, at Victor's request. **Question:** with each query repeated exactly (no fuzzing), result caches off on both sides and every other cache warm, how does Lakeserve on 4× m8gd.4xlarge compare with Snowflake Large?

## Setup

- **Lakeserve:** cluster "sfbench" (us-west-2), with an m8gd.large coordinator and 4× m8gd.4xlarge workers, priced at $3.87/h. Deployed fresh before this run, which followed the fuzzed fix18 run of the same day.
- **Snowflake:** warehouse `BENCH_L` (Large, Snowflake 10.42.104), priced at $24/h.
- **Dataset:** sf1, the same tables as the other sf1 records (`CONTRAST_BENCH.PUBLIC.SF1_*`; `glue.lakeserve_sfbench.*`).
- **Protocol:** `bench.py run --engines lakeserve,snowflake --runs 5` with no `--fuzz`. The same query text runs 6 times on both engines in parallel. The first run is shown in parentheses, and the median is over runs 2–6.
- **Caches:** Snowflake has `USE_CACHED_RESULT=FALSE` and Lakeserve has `lakeserve.reuse.enabled=false`. The Snowflake warehouse disk cache and Lakeserve's page, metadata, SSD and cardinality-history caches stay warm.
- **Load:** the 2XL vs 4x16xl run (a separate cluster and warehouse) ran at the same time from the same driver host.

## Builds

- **Lakeserve fix18:** main through #334 (`fa7de428` + `06097b02`), without #333 and #340. DataFusion fork `70af10d5214957fd6a673ea5fceb9bac642cc26f` and arrow-rs `7d1954ae4e063c12ce189c8600d9df315e6a89b2`, built with fast-release. sha256 `935ef7151dca96f16657491dcbf383232e2d5d40397c230e2d41fff7aea6bc45`.

## Summary

| Suite | Lakeserve | Snowflake Large | Faster | Lakeserve $ | Snowflake $ | Lakeserve wins |
|---|---:|---:|---|---:|---:|---:|
| Standard, warm | 28.3 s | 52.7 s | Lakeserve 1.86× | $0.030 | $0.351 | 11 of 11 |
| Heavy, warm | 96.0 s | 144.8 s | Lakeserve 1.51× | $0.103 | $0.965 | 6 of 8 |

The losses are h01 (11.30 s vs 10.74 s) and h02 (14.24 s vs 12.42 s), both about 1.1×. These match the fuzzed run, where h02 v0 and v3 also trail.

## Results

**Standard, warm (unfuzzed)** (run 2026-11-25T03:18:16+00:00, fuzz=False): median of 5 timed rounds, first run in parentheses.

| Query | Lakeserve | Snowflake | Faster | Lakeserve $ | Snowflake $ | Answers |
|---|---:|---:|---|---:|---:|---|
| q01_filter_one_cve | 0.28 s (0.83) | 0.63 s (2.79) | Lakeserve 2.3x | $0.0003 | $0.0042 | match |
| q02_filter_many_columns | 1.71 s (1.97) | 2.03 s (2.25) | Lakeserve 1.2x | $0.0018 | $0.0135 | match |
| q03_filter_text_search | 1.72 s (2.28) | 3.58 s (3.93) | Lakeserve 2.1x | $0.0019 | $0.0239 | match |
| q04_filter_ranges | 2.96 s (3.25) | 4.01 s (4.50) | Lakeserve 1.4x | $0.0032 | $0.0267 | match |
| q05_join_basic | 2.41 s (2.84) | 2.77 s (3.33) | Lakeserve 1.1x | $0.0026 | $0.0184 | match |
| q06_join_weekly_trend_dedup | 6.62 s (6.63) | 11.84 s (12.52) | Lakeserve 1.8x | $0.0071 | $0.0790 | match |
| q07_four_joins_kev | 0.66 s (0.89) | 2.58 s (2.93) | Lakeserve 3.9x | $0.0007 | $0.0172 | match |
| q08_six_joins_compliance | 2.90 s (3.67) | 5.62 s (6.23) | Lakeserve 1.9x | $0.0031 | $0.0374 | match |
| q09_snapshot_on_snapshot | 2.44 s (2.45) | 6.83 s (6.94) | Lakeserve 2.8x | $0.0026 | $0.0455 | match |
| q10_history_join_history | 2.37 s (2.59) | 6.00 s (6.20) | Lakeserve 2.5x | $0.0025 | $0.0400 | match |
| q11_rollup_cube | 4.27 s (4.29) | 6.75 s (7.03) | Lakeserve 1.6x | $0.0046 | $0.0450 | match |
| **Total** | **28.3 s** | **52.7 s** | Lakeserve 1.86x | **$0.030** | **$0.351** | |

**Heavy, warm (unfuzzed)** (run 2026-11-25T03:32:49+00:00, fuzz=False): median of 5 timed rounds, first run in parentheses.

| Query | Lakeserve | Snowflake | Faster | Lakeserve $ | Snowflake $ | Answers |
|---|---:|---:|---|---:|---:|---|
| h01_exposure_history_wide | 11.30 s (11.66) | 10.74 s (10.26) | Snowflake 1.1x | $0.0121 | $0.0716 | match |
| h02_remediation_age | 14.24 s (14.58) | 12.42 s (12.29) | Snowflake 1.1x | $0.0153 | $0.0828 | match |
| h03_top_cves_per_team | 7.46 s (7.48) | 11.91 s (11.99) | Lakeserve 1.6x | $0.0080 | $0.0794 | match |
| h04_weekly_churn | 19.64 s (19.66) | 24.97 s (25.58) | Lakeserve 1.3x | $0.0211 | $0.1664 | match |
| h05_file_path_search | 5.93 s (5.60) | 10.43 s (10.76) | Lakeserve 1.8x | $0.0064 | $0.0696 | match |
| h06_account_exposure | 18.28 s (18.41) | 33.91 s (35.30) | Lakeserve 1.9x | $0.0196 | $0.2261 | match |
| h07_cube_two_weeks | 14.87 s (15.01) | 33.78 s (34.78) | Lakeserve 2.3x | $0.0160 | $0.2252 | match |
| h08_scanner_overlap | 4.30 s (4.22) | 6.64 s (6.62) | Lakeserve 1.5x | $0.0046 | $0.0443 | match |
| **Total** | **96.0 s** | **144.8 s** | Lakeserve 1.51x | **$0.103** | **$0.965** | |


## Correctness

All answers matched on every round of both suites. There were no errors or timeouts.

## Caveats

- Repeating exact query text gives Lakeserve's cardinality history exact observations, and its validator may plan the 4th run of a fingerprint without history. No query here showed a slow round.
- The same suites were used to develop the fixes (tuning bias).
- Raw results: `/mnt/flowbuild/agents/capy-jacob/sf-iceberg-bench/results/sf1-{std,heavy}-fix18-warm/` on Research; results.json is also in `raw/`.
