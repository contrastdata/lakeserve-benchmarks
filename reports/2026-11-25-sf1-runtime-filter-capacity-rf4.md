# sf1: runtime filters for large build sides (h01), rf3 and rf4 vs main11

Thread EMBB-104 (subagent "Runtime filters for large builds (h01)"), 2026-11-25.

## Question

h01 joins findings (about 3.5B rows after `status <> 'fixed'`) to asset_snapshots with `internet_exposed = TRUE` (205M rows, about 51M keys per worker). The probe side was shuffled whole (894M rows, 30.9 GB per worker) even though only about 16% of its rows match. Does applying the join's runtime filter to large build sides cut that traffic and the query time, without slowing other queries?

## Cause (measured)

The runtime filter was planned but abandoned on every worker. A new EXPLAIN ANALYZE metric on `RuntimeFilterBuildExec` showed `filter_max_keys=41.20 M, filter_abandoned=1` with 51M build keys per owner. Three caps applied:
1. The planner's traffic bound allowed one byte of filter per estimated probe row. The estimate was 824M rows, which gives 41.2M keys per owner.
2. A fixed 64 MiB budget that a producer held for all owners' parts gave 13.4M keys per owner at 4 owners.
3. A part over 32 MiB does not fit in one mesh frame (64 MiB payload limit).

## Builds

- **main11:** contrastdata/lakeserve origin/main 666b1a0d, DataFusion fork 1ef2343, arrow-rs fork 7d1954a, profile fast-release. Baseline numbers are from the parent's runs `sf1-heavy-main11-warm2`, `sf1-heavy-main11-fuzz`, `sf1-std-main11-warm` and `sf1-std-main11-fuzz`.
- **rf3:** 666b1a0d plus commit 7bbfa286, "Apply runtime filters to large build sides", on branch `capy/runtime-filter-capacity`. Same forks and profile.
- **rf4:** rf3 merged with origin/main 31ba6a9a (#355, #353) at merge commit 3fda806f. Same forks and profile.
- rf1 and rf2 were intermediate builds. rf1 had the producer budget and chunking but no planner fix, and h01 ran 11.4–11.6 s, unchanged. rf2 added the metrics that showed the planner cap.

## Setup

- **Cluster sfbench:** m8gd.large coordinator plus 4× m8gd.4xlarge workers, us-west-2, priced at $3.87/h.
- **Data:** Iceberg sf1 in Glue database lakeserve_sfbench, on S3 bucket lakeserve-bench-289473115160-usw2.
- **Protocol:** bench.py with 5 timed rounds (median shown, minimum beside it), warm and `--fuzz`. `lakeserve.reuse.enabled = false`.
- **Single-query runs:** lsraw.py, unfuzzed, after one warmup.
- **Load:** the cluster is shared with the parent's runs under a lock, so no other load ran during these measurements.

## h01, EXPLAIN ANALYZE, per worker

| build | probe ShuffleReaderExec rows | bytes | filter keys/owner | filter part | wall time over 3 runs |
|---|---:|---:|---:|---:|---|
| main11 | 893.8 M | 30.9 GB | none (abandoned) | none | 11.62 / 11.73 / 11.73 s |
| rf3 | 196.4 M | 6.8 GB | 50.5 M | 64 MiB | 7.69 / 7.59 / 7.77 s |
| rf4 | 178.8 M | 6.2 GB | 50.5 M | 64 MiB | 7.13 / 7.14 / 7.26 s |

## Suites, rf4 vs main11 (median of 5 rounds)

### sf1-heavy-main11-warm2 -> sf1-heavy-rf4-warm
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 11.87 | 7.72 | -34.9% | 11.72 | 7.50 | match |
| h02_remediation_age | 11.28 | 6.41 | -43.2% | 11.19 | 6.22 | match |
| h03_top_cves_per_team | 7.03 | 6.99 | -0.6% | 6.92 | 6.64 | match |
| h04_weekly_churn | 15.03 | 14.73 | -2.0% | 14.77 | 14.36 | match |
| h05_file_path_search | 6.20 | 6.00 | -3.3% | 6.04 | 5.82 | match |
| h06_account_exposure | 19.90 | 18.38 | -7.6% | 19.76 | 18.14 | match |
| h07_cube_two_weeks | 11.12 | 10.71 | -3.6% | 10.68 | 10.42 | match |
| h08_scanner_overlap | 3.76 | 3.66 | -2.5% | 3.72 | 3.56 | match |
| total | 86.18 | 74.60 | -13.4% | | | |

### sf1-heavy-main11-fuzz -> sf1-heavy-rf4-fuzz
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 25.51 | 25.30 | -0.8% | 11.06 | 7.53 | match |
| h02_remediation_age | 8.26 | 8.05 | -2.5% | 5.02 | 4.39 | match |
| h03_top_cves_per_team | 6.38 | 6.30 | -1.2% | 1.37 | 1.40 | match |
| h04_weekly_churn | 11.50 | 11.59 | +0.7% | 7.42 | 7.54 | match |
| h05_file_path_search | 6.45 | 6.48 | +0.5% | 5.66 | 5.96 | match |
| h06_account_exposure | 12.37 | 12.21 | -1.3% | 11.32 | 11.36 | match |
| h07_cube_two_weeks | 10.69 | 10.81 | +1.2% | 1.54 | 1.54 | match |
| h08_scanner_overlap | 5.92 | 5.82 | -1.6% | 2.69 | 2.65 | match |
| total | 87.07 | 86.57 | -0.6% | | | |

### sf1-std-main11-warm -> sf1-std-rf4-warm
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.28 | 0.28 | +2.3% | 0.27 | 0.28 | match |
| q02_filter_many_columns | 1.76 | 1.66 | -5.5% | 1.65 | 1.64 | match |
| q03_filter_text_search | 1.72 | 1.73 | +0.2% | 1.69 | 1.69 | match |
| q04_filter_ranges | 3.20 | 3.08 | -3.8% | 3.12 | 3.07 | match |
| q05_join_basic | 2.60 | 2.53 | -3.0% | 2.58 | 2.49 | match |
| q06_join_weekly_trend_dedup | 6.02 | 5.94 | -1.2% | 5.95 | 5.89 | match |
| q07_four_joins_kev | 0.61 | 0.63 | +4.4% | 0.60 | 0.62 | match |
| q08_six_joins_compliance | 3.04 | 2.93 | -3.6% | 2.92 | 2.89 | match |
| q09_snapshot_on_snapshot | 2.48 | 2.42 | -2.4% | 2.33 | 2.38 | match |
| q10_history_join_history | 2.44 | 2.41 | -1.3% | 2.40 | 2.40 | match |
| q11_rollup_cube | 3.46 | 3.58 | +3.6% | 3.38 | 3.42 | match |
| total | 27.60 | 27.19 | -1.5% | | | |

### sf1-std-main11-fuzz -> sf1-std-rf4-fuzz
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.46 | 0.46 | -0.9% | 0.38 | 0.39 | match |
| q02_filter_many_columns | 1.80 | 1.72 | -4.3% | 1.72 | 1.69 | match |
| q03_filter_text_search | 2.02 | 1.97 | -2.3% | 1.78 | 1.76 | match |
| q04_filter_ranges | 3.94 | 3.82 | -2.9% | 2.16 | 2.04 | match |
| q05_join_basic | 2.52 | 2.47 | -1.9% | 1.34 | 1.38 | match |
| q06_join_weekly_trend_dedup | 3.67 | 3.58 | -2.4% | 1.74 | 1.79 | match |
| q07_four_joins_kev | 0.66 | 0.63 | -4.3% | 0.39 | 0.37 | match |
| q08_six_joins_compliance | 2.39 | 2.24 | -6.6% | 2.00 | 1.95 | match |
| q09_snapshot_on_snapshot | 2.44 | 2.38 | -2.8% | 2.15 | 2.25 | match |
| q10_history_join_history | 3.39 | 3.21 | -5.1% | 1.66 | 1.60 | match |
| q11_rollup_cube | 3.62 | 3.59 | -0.8% | 3.21 | 3.39 | match |
| total | 26.91 | 26.07 | -3.1% | | | |


## Suites, rf3 vs main11

### sf1-heavy-main11-warm2 -> sf1-heavy-rf3-warm
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 11.87 | 7.91 | -33.3% | 11.72 | 7.70 | match |
| h02_remediation_age | 11.28 | 6.59 | -41.6% | 11.19 | 6.45 | match |
| h03_top_cves_per_team | 7.03 | 7.13 | +1.4% | 6.92 | 7.03 | match |
| h04_weekly_churn | 15.03 | 14.99 | -0.2% | 14.77 | 14.89 | match |
| h05_file_path_search | 6.20 | 6.15 | -0.9% | 6.04 | 5.98 | match |
| h06_account_exposure | 19.90 | 18.67 | -6.2% | 19.76 | 18.58 | match |
| h07_cube_two_weeks | 11.12 | 10.94 | -1.6% | 10.68 | 10.65 | match |
| h08_scanner_overlap | 3.76 | 3.71 | -1.3% | 3.72 | 3.69 | match |
| total | 86.18 | 76.08 | -11.7% | | | |

### sf1-heavy-main11-fuzz -> sf1-heavy-rf3-fuzz
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| h01_exposure_history_wide | 25.51 | 25.38 | -0.5% | 11.06 | 7.49 | match |
| h02_remediation_age | 8.26 | 7.87 | -4.7% | 5.02 | 4.46 | match |
| h03_top_cves_per_team | 6.38 | 6.23 | -2.3% | 1.37 | 1.43 | match |
| h04_weekly_churn | 11.50 | 11.49 | -0.1% | 7.42 | 7.49 | match |
| h05_file_path_search | 6.45 | 6.63 | +2.8% | 5.66 | 5.59 | match |
| h06_account_exposure | 12.37 | 12.45 | +0.7% | 11.32 | 11.50 | match |
| h07_cube_two_weeks | 10.69 | 10.35 | -3.2% | 1.54 | 1.51 | match |
| h08_scanner_overlap | 5.92 | 5.81 | -1.8% | 2.69 | 2.65 | match |
| total | 87.07 | 86.21 | -1.0% | | | |

### sf1-std-main11-warm -> sf1-std-rf3-warm
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.28 | 0.28 | +1.7% | 0.27 | 0.28 | match |
| q02_filter_many_columns | 1.76 | 1.65 | -6.0% | 1.65 | 1.64 | match |
| q03_filter_text_search | 1.72 | 1.71 | -1.0% | 1.69 | 1.68 | match |
| q04_filter_ranges | 3.20 | 3.01 | -5.9% | 3.12 | 2.98 | match |
| q05_join_basic | 2.60 | 2.55 | -2.2% | 2.58 | 2.50 | match |
| q06_join_weekly_trend_dedup | 6.02 | 5.87 | -2.4% | 5.95 | 5.70 | match |
| q07_four_joins_kev | 0.61 | 0.62 | +2.6% | 0.60 | 0.60 | match |
| q08_six_joins_compliance | 3.04 | 2.95 | -3.0% | 2.92 | 2.81 | match |
| q09_snapshot_on_snapshot | 2.48 | 2.39 | -3.6% | 2.33 | 2.33 | match |
| q10_history_join_history | 2.44 | 2.39 | -2.1% | 2.40 | 2.38 | match |
| q11_rollup_cube | 3.46 | 3.66 | +5.8% | 3.38 | 3.51 | match |
| total | 27.60 | 27.08 | -1.9% | | | |

### sf1-std-main11-fuzz -> sf1-std-rf3-fuzz
| query | base median s | new median s | change | base min | new min | answers |
|---|---:|---:|---:|---:|---:|---|
| q01_filter_one_cve | 0.46 | 0.46 | -0.6% | 0.38 | 0.40 | match |
| q02_filter_many_columns | 1.80 | 1.81 | +0.5% | 1.72 | 1.72 | match |
| q03_filter_text_search | 2.02 | 2.02 | +0.2% | 1.78 | 1.78 | match |
| q04_filter_ranges | 3.94 | 3.79 | -3.8% | 2.16 | 2.06 | match |
| q05_join_basic | 2.52 | 2.50 | -0.7% | 1.34 | 1.38 | match |
| q06_join_weekly_trend_dedup | 3.67 | 3.55 | -3.3% | 1.74 | 1.90 | match |
| q07_four_joins_kev | 0.66 | 0.71 | +8.6% | 0.39 | 0.36 | match |
| q08_six_joins_compliance | 2.39 | 2.23 | -6.7% | 2.00 | 1.98 | match |
| q09_snapshot_on_snapshot | 2.44 | 2.39 | -2.4% | 2.15 | 2.18 | match |
| q10_history_join_history | 3.39 | 3.13 | -7.6% | 1.66 | 1.68 | match |
| q11_rollup_cube | 3.62 | 3.49 | -3.5% | 3.21 | 3.17 | match |
| total | 26.91 | 26.08 | -3.1% | | | |


## Correctness

Every answer in every suite matches on rf3 and rf4. There were no errors and no timeouts.

## Caveats

- **Fuzzed h01:** the median does not move, because the rounds with `internet_exposed = FALSE` have a build of about 275M keys per owner, past the 512 MiB budget. Those rounds run unfiltered, as on main, and such a filter would keep about 84% of probe rows anyway. The TRUE rounds drop from 12.9 to 8.1 s and from 11.1 to 7.5 s.
- **Small slower readings:** q07 (+4.4% warm on 0.6 s) and q11 (+3.6% warm) are inside the standard suite's noise of about 5%. On rf3, q11 read +5.8% warm but −3.5% fuzzed.
- **Baseline:** rf4 contains main 31ba6a9a, while main11 is 666b1a0d. The main12 (31ba6a9a) baseline was not ready when this record was written.
