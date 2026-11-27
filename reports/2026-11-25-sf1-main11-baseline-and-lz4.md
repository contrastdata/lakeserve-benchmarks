# sf1 Lakeserve main11 (origin/main 666b1a0d) baseline, and lz4 mesh compression A/B, on 4× m8gd.4xlarge (2026-11-25)

Thread EMBB-104. **Questions:**
1. Where does the newest main stand on the sf1 suites, as the baseline for the h01/h02 fixes?
2. Does compressing exchange traffic with lz4 help on this network-bound cluster?

## Setup

- **Lakeserve:** cluster "sfbench" (us-west-2), m8gd.large coordinator and 4× m8gd.4xlarge workers, $3.87/h. Lakeserve only. The Snowflake column repeats the Large numbers from the main10 session of the same day ([record](2026-11-25-sf1-main10-strict-and-join-reuse.md)); this session did not rerun Snowflake.
- **Dataset:** sf1 (`glue.lakeserve_sfbench.*`).
- **Protocol:** `bench.py run --engines lakeserve --runs 5 [--fuzz]`: the first run is in parentheses, and the median is over runs 2–6. `lakeserve.reuse.enabled=false`. Page, metadata, SSD and history caches stay warm.
- **lz4:** the same main11 binary, started with `LAKESERVE_MESH__COMPRESSION=lz4` (the server's `mesh.compression`, default `none`). It was shipped as a self-extracting wrapper (`main11-lz4b`, sha256 of the wrapper published beside it).

## Builds

- **main11:** contrastdata/lakeserve `666b1a0d` (#352), DataFusion fork `1ef2343` (#121), arrow-rs fork `7d1954a` (#10). fast-release, built on Ubuntu 24.04 m8gd.8xlarge with Rust 1.99.0. sha256 `9a8d43aa1d34ad508a86b0e71b02a6b8703d085e3f13264b90a4d48c5a0c512a`, at `s3://lakeserve-bench-289473115160-usw2/tmp/sfbench-bin/main11/lakeserve`.

## Summary

- **main11 vs main10 (a86a86b5):** heavy warm went from 98.0 to 86.2 s, mostly through h02 (14.65 to 11.28 s, now ahead of Snowflake's 12.45 s), h04 (19.8 to 15.0 s) and h07 (15.2 to 11.1 s). Standard warm went from 28.4 to 27.6 s. h01 is unchanged at 11.87 s against Snowflake's 10.63 s.
- **lz4 mesh compression: rejected.**
  - Heavy warm got 20% slower overall (h06 +78%, h01 +9%, h03 +8%).
  - Heavy fuzzed was +2.4%; h01 −19% there, but h06 +45%.
  - Standard was unchanged.
  - One heavy fuzzed round failed with `exchange stream: mesh connection closed` on a worker. No baseline run had that error, so the compressed path may have a stability issue worth a look.
- **Incident:** the first main11 heavy run was invalid. A queued job of mine took the cluster lock (my lock holder had died with its shell) and restarted every node mid-run, causing "server is shutting down" errors. It was rerun cleanly as `sf1-heavy-main11-warm2` with 0 errors. It was not a defect in main.

All answers match in every run shown.

## Results

**Heavy, warm** (main11 finished 2026-11-25T20:59:12+00:00, lz4 finished 2026-11-25T21:38:51+00:00): median of 5 timed rounds, first run in parentheses.

| Query | main11 | main11 + lz4 mesh | lz4 vs main11 | main10 (a86a86b5) | Snowflake Large (main10 session) | Answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 11.87 s (12.54) | 12.94 s (13.48) | +9.0% | 11.97 s | 10.63 s | match |
| h02_remediation_age | 11.28 s (11.31) | 11.10 s (11.53) | -1.7% | 14.65 s | 12.45 s | match |
| h03_top_cves_per_team | 7.03 s (7.79) | 7.60 s (8.24) | +8.1% | 7.69 s | 11.90 s | match |
| h04_weekly_churn | 15.03 s (16.10) | 15.40 s (16.34) | +2.5% | 19.84 s | 25.32 s | match |
| h05_file_path_search | 6.20 s (6.50) | 5.98 s (6.11) | -3.6% | 5.75 s | 10.32 s | match |
| h06_account_exposure | 19.90 s (20.81) | 35.47 s (34.71) | +78.3% | 18.72 s | 34.92 s | match |
| h07_cube_two_weeks | 11.12 s (11.03) | 10.87 s (11.08) | -2.2% | 15.17 s | 33.18 s | match |
| h08_scanner_overlap | 3.76 s (4.03) | 3.87 s (3.87) | +2.9% | 4.26 s | 7.10 s | match |
| **Total** | **86.2 s** | **103.2 s** | +19.8% | 98.0 s | 145.8 s | |

**Standard, warm** (main11 finished 2026-11-25T21:02:43+00:00, lz4 finished 2026-11-25T21:41:39+00:00): median of 5 timed rounds, first run in parentheses.

| Query | main11 | main11 + lz4 mesh | lz4 vs main11 | main10 (a86a86b5) | Snowflake Large (main10 session) | Answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.28 s (0.57) | 0.28 s (0.56) | +1.8% | 0.27 s | 0.60 s | match |
| q02_filter_many_columns | 1.76 s (1.94) | 1.67 s (1.91) | -5.0% | 1.66 s | 1.89 s | match |
| q03_filter_text_search | 1.72 s (2.08) | 1.69 s (2.03) | -1.6% | 1.74 s | 3.47 s | match |
| q04_filter_ranges | 3.20 s (3.47) | 3.02 s (3.19) | -5.7% | 2.86 s | 4.15 s | match |
| q05_join_basic | 2.60 s (2.88) | 2.59 s (2.70) | -0.6% | 2.41 s | 2.66 s | match |
| q06_join_weekly_trend_dedup | 6.02 s (6.34) | 6.19 s (6.38) | +3.0% | 6.58 s | 11.97 s | match |
| q07_four_joins_kev | 0.61 s (0.89) | 0.65 s (0.83) | +7.4% | 0.61 s | 2.66 s | match |
| q08_six_joins_compliance | 3.04 s (3.59) | 3.01 s (3.43) | -0.8% | 2.94 s | 5.62 s | match |
| q09_snapshot_on_snapshot | 2.48 s (2.52) | 2.53 s (2.58) | +2.1% | 2.48 s | 6.62 s | match |
| q10_history_join_history | 2.44 s (2.65) | 2.52 s (2.75) | +3.3% | 2.36 s | 5.90 s | match |
| q11_rollup_cube | 3.46 s (3.52) | 3.43 s (3.17) | -0.9% | 4.47 s | 6.64 s | match |
| **Total** | **27.6 s** | **27.6 s** | -0.0% | 28.4 s | 52.2 s | |

**Heavy, fuzzed** (main11 finished 2026-11-25T21:11:18+00:00, lz4 finished 2026-11-25T21:50:45+00:00): median of 5 timed rounds, first run in parentheses.

| Query | main11 | main11 + lz4 mesh | lz4 vs main11 | main10 (a86a86b5) | Snowflake Large (main10 session) | Answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 25.51 s (11.62) | 20.61 s (13.00) | -19.2% | 26.60 s | 52.45 s | match |
| h02_remediation_age | 8.26 s (11.03) | 8.26 s (11.23) | -0.0% | 8.67 s | 13.82 s | match |
| h03_top_cves_per_team | 6.38 s (6.90) | 6.91 s (7.69) | +8.3% | 6.71 s | 10.98 s | match |
| h04_weekly_churn | 11.50 s (14.85) | 12.36 s (15.74) | +7.4% | 15.18 s | 19.77 s | match |
| h05_file_path_search | 6.45 s (6.14) | 6.44 s (6.01) | -0.0% | 6.18 s | 11.75 s | match |
| h06_account_exposure | 12.37 s (19.64) | 17.98 s (34.92) | +45.4% | 11.75 s | 19.20 s | match |
| h07_cube_two_weeks | 10.69 s (10.68) | 10.46 s (10.82) | -2.1% | 13.52 s | 30.54 s | match |
| h08_scanner_overlap | 5.92 s (3.73) | 6.18 s (3.82) | +4.4% | 7.04 s | 10.65 s | match |
| **Total** | **87.1 s** | **89.2 s** | +2.4% | 95.6 s | 169.2 s | |

**Standard, fuzzed** (main11 finished 2026-11-25T21:14:10+00:00, lz4 finished 2026-11-25T21:53:39+00:00): median of 5 timed rounds, first run in parentheses.

| Query | main11 | main11 + lz4 mesh | lz4 vs main11 | main10 (a86a86b5) | Snowflake Large (main10 session) | Answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.46 s (0.28) | 0.47 s (0.38) | +1.0% | 0.45 s | 0.63 s | match |
| q02_filter_many_columns | 1.80 s (2.00) | 1.80 s (1.92) | +0.3% | 1.71 s | 2.03 s | match |
| q03_filter_text_search | 2.02 s (1.92) | 2.01 s (2.12) | -0.7% | 2.04 s | 3.87 s | match |
| q04_filter_ranges | 3.94 s (3.36) | 3.86 s (3.22) | -1.9% | 3.56 s | 4.79 s | match |
| q05_join_basic | 2.52 s (2.55) | 2.49 s (2.69) | -1.2% | 2.32 s | 2.38 s | match |
| q06_join_weekly_trend_dedup | 3.67 s (5.95) | 3.72 s (6.36) | +1.4% | 3.96 s | 7.20 s | match |
| q07_four_joins_kev | 0.66 s (0.70) | 0.64 s (0.74) | -1.6% | 0.67 s | 2.45 s | match |
| q08_six_joins_compliance | 2.39 s (3.16) | 2.27 s (3.08) | -5.1% | 2.30 s | 3.90 s | match |
| q09_snapshot_on_snapshot | 2.44 s (2.36) | 2.58 s (2.51) | +5.6% | 2.47 s | 7.06 s | match |
| q10_history_join_history | 3.39 s (2.54) | 3.67 s (2.64) | +8.3% | 3.08 s | 8.55 s | match |
| q11_rollup_cube | 3.62 s (3.53) | 3.32 s (3.42) | -8.3% | 4.48 s | 6.58 s | match |
| **Total** | **26.9 s** | **26.8 s** | -0.3% | 27.0 s | 49.4 s | |

