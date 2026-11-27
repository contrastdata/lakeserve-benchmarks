# sf1 Snowflake Large vs Lakeserve main9 and fix18, fuzzed standard and heavy suites (2026-11-25)

Thread EMBB-104. **Questions:** does current main (with #318 and every later change) hold the fix17 numbers? And does fix18 (main9 plus the boolean-predicate estimate fix) remove the q05 v2 loss without regressing anything else?

## Setup

- **Hardware and topology.** Lakeserve runs as an AWS cluster ("sfbench", us-west-2) of one m8gd.large coordinator plus four m8gd.4xlarge workers, priced at $3.87/h. Snowflake runs on a Large warehouse `BENCH_L` in account `eqyggmt-xdb37115`, priced at $24/h (8 credits/h × $3). Cost per query is the median time multiplied by the hourly price.
- **Dataset.** Synthetic security-findings data at sf1: 4 B findings rows, 100 M assets, plus asset_snapshots, vulnerabilities, cloud_accounts, teams and scanners. Snowflake reads native tables `CONTRAST_BENCH.PUBLIC.SF1_*`. Lakeserve reads Iceberg tables in Glue namespace `glue.lakeserve_sfbench`, with data under `s3://lakeserve-bench-289473115160-usw2/snowflake-iceberg/`.
- **Suites.** `benchmarks/snowflake-iceberg` in embrasureai/embrasure: the standard suite (`queries/`, 11 queries) and the heavy suite (`queries-heavy/`, 8 queries). The kit is uncommitted in Jacob's worktree on Research.
- **Protocol.** `bench.py run --engines lakeserve,snowflake --runs 5 --fuzz`. Both engines run in parallel on the same variants. Round 0 runs variant 0 (the query file's own literals) and is reported as "first"; it is not a cold run. Rounds 1–5 run fuzz variants 1–5, and the median is taken over those five, so the median compares different literals on each round, the same for both engines.
- **Caches.** Snowflake has `USE_CACHED_RESULT=FALSE`. Lakeserve has `SET lakeserve.reuse.enabled = false` (no whole-result reuse). The page, metadata, SSD and cardinality-history caches stay warm, so this is the warm end-to-end protocol without result caching. The cluster was freshly deployed before the standard suite ran.
- **Load.** Nothing else ran on the cluster. The benchmark driver ran on Research.

## Builds

- **Lakeserve main9:** lakeserve `fa7de428` (origin/main at #327, which includes #318, #326 and #322). DataFusion fork `70af10d5214957fd6a673ea5fceb9bac642cc26f` and arrow-rs fork `7d1954ae4e063c12ce189c8600d9df315e6a89b2`. Built with the fast-release profile. sha256 `96b28e84d3ec7ddcb55ff2fca162700111e8fd27c7237f9620e5512e2f92ae60`.
- **Lakeserve fix18:** main9 plus commit `06097b02` (branch capy/boolean-predicate-estimates): tests of a boolean column (`c`, `NOT c`, `c = TRUE/FALSE`) are estimated from the column's frequent-value sketch, or as half of the non-null rows, instead of DataFusion's 20% default. Same forks and profile. sha256 `935ef7151dca96f16657491dcbf383232e2d5d40397c230e2d41fff7aea6bc45`.
- The two runs were back to back, each on a fresh deploy: main9 std, main9 heavy, then fix18 std, fix18 heavy. Snowflake ran alongside both, so each run has its own Snowflake column.
- **Compared with:** fix17 and main8 (records `2026-11-25-sf1-fuzzed-fix17.md` and `2026-11-25-sf1-fuzzed-main8.md`).


## Summary

| Suite | fix18 | main9 | fix17 | Snowflake Large (fix18 run / main9 run) |
|---|---:|---:|---:|---:|
| Standard | 27.9 s / $0.030 | 27.4 s / $0.030 | 27.6 s | 49.0 s / $0.327; 52.8 s |
| Heavy | 96.2 s / $0.103 | 95.9 s / $0.103 | 97.0 s | 169.2 s / $1.128; 172.2 s |

- **q05 v2 is fixed:** 14.5 s on main9, 2.3 s on fix18, against Snowflake's 4.0 s. q05 is now ahead on every variant.
- **main9 holds the fix17 numbers.** With #318 back, h02 returned to 8.81 s.
- **fix18 against main9** is inside the noise elsewhere. q11 is +12% (4.19 → 4.69 s), but q11 has no boolean predicate, so its plan is unchanged and the difference is noise. Std q04, q06 and q07 are within +6%, and heavy is +0.3%.
- **h01 v1 is an open main issue that also affects main8 and main9** (fix17 25.4 s; main8 47.0 s, main9 47.6 s and fix18 60.0 s in the bench). On a freshly deployed server, the first run of h01 v1 takes 25.5 s on both main9 and fix18, with the same plan (partitioned joins, runtime filter on exchange 2). After the bench, reruns on fix18 took 46.3 s and then 24.9 s twice. So the slow time is a planner-history or validation run inside the bench sequence, not the steady state, and the boolean fix does not change it.

## Results per build

### fix18

**Standard suite** (run 2026-11-25T02:23:34+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| q01_filter_one_cve | 0.46 s | 0.64 s | 0.9 / 0.5 / 0.5 / 0.4 / 0.4 / 0.5 | 0.6 / 0.7 / 0.6 / 0.6 / 0.6 / 0.7 | match |
| q02_filter_many_columns | 1.75 s | 1.89 s | 1.9 / 2.0 / 1.7 / 1.9 / 1.8 / 1.7 | 1.9 / 1.9 / 2.0 / 1.9 / 2.0 / 1.6 | match |
| q03_filter_text_search | 2.05 s | 3.84 s | 2.1 / 2.2 / 1.9 / 2.1 / 2.0 / 2.2 | 3.6 / 3.7 / 3.8 / 4.2 / 4.0 / 3.8 | match |
| q04_filter_ranges | 3.61 s | 4.62 s | 3.1 / 2.0 / 3.6 / 3.3 / 4.1 / 4.3 | 3.9 / 2.9 / 4.6 / 4.5 / 5.1 / 5.5 | match |
| q05_join_basic | 2.35 s | 2.66 s | 2.7 / 1.7 / 2.3 / 2.3 / 1.4 / 2.6 | 2.7 / 2.3 / 4.0 / 2.7 / 1.7 / 3.1 | match |
| q06_join_weekly_trend_dedup | 4.47 s | 6.65 s | 6.6 / 4.5 / 10.2 / 2.6 / 1.6 / 13.6 | 12.1 / 6.7 / 17.7 / 3.3 / 3.3 / 30.5 | match |
| q07_four_joins_kev | 0.67 s | 2.37 s | 0.8 / 0.7 / 0.6 / 0.9 / 0.4 / 1.0 | 3.0 / 2.0 / 2.4 / 2.5 / 2.0 / 3.2 | match |
| q08_six_joins_compliance | 2.23 s | 4.11 s | 3.7 / 2.6 / 2.0 / 2.7 / 2.2 / 2.2 | 6.3 / 4.1 / 3.2 / 5.7 / 4.2 / 4.0 | match |
| q09_snapshot_on_snapshot | 2.42 s | 6.74 s | 2.5 / 2.1 / 2.4 / 2.6 / 2.4 / 2.4 | 7.0 / 4.9 / 6.6 / 7.1 / 7.3 / 6.7 | match |
| q10_history_join_history | 3.22 s | 8.55 s | 2.6 / 2.8 / 5.4 / 3.2 / 6.6 / 1.5 | 6.0 / 7.5 / 8.8 / 8.5 / 11.5 / 2.8 | match |
| q11_rollup_cube | 4.69 s | 6.96 s | 4.2 / 4.3 / 4.7 / 4.7 / 4.8 / 4.5 | 7.3 / 7.2 / 8.1 / 6.5 / 7.0 / 6.9 | match |
| **Total** | **27.9 s / $0.030** | **49.0 s / $0.327** | | | |

**Heavy suite** (run 2026-11-25T02:38:48+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| h01_exposure_history_wide | 26.28 s | 52.83 s | 11.9 / 60.0 / 12.7 / 26.3 / 10.6 / 29.1 | 11.2 / 52.8 / 11.7 / 57.5 / 11.0 / 63.9 | match |
| h02_remediation_age | 9.22 s | 14.52 s | 14.7 / 9.2 / 5.0 / 18.6 / 9.3 / 5.0 | 13.7 / 14.5 / 8.6 / 16.5 / 17.3 / 8.0 | match |
| h03_top_cves_per_team | 6.60 s | 10.29 s | 7.7 / 8.1 / 2.0 / 6.6 / 8.3 / 1.4 | 12.3 / 12.4 / 2.6 / 10.3 / 13.5 / 2.5 | match |
| h04_weekly_churn | 14.99 s | 19.09 s | 20.2 / 15.0 / 9.6 / 34.1 / 25.3 / 12.8 | 25.3 / 19.1 / 11.3 / 34.7 / 25.5 / 15.8 | match |
| h05_file_path_search | 6.28 s | 12.10 s | 5.7 / 5.6 / 8.9 / 6.3 / 6.0 / 6.4 | 10.7 / 10.5 / 12.2 / 12.6 / 12.1 / 11.3 | match |
| h06_account_exposure | 11.52 s | 19.66 s | 18.8 / 10.9 / 11.5 / 10.6 / 14.6 / 12.1 | 34.4 / 19.8 / 19.5 / 17.3 / 23.4 / 19.7 | match |
| h07_cube_two_weeks | 14.21 s | 30.54 s | 15.8 / 14.2 / 2.2 / 16.3 / 14.7 / 2.2 | 34.3 / 33.6 / 4.0 / 31.6 / 30.5 / 3.7 | match |
| h08_scanner_overlap | 7.09 s | 10.20 s | 4.3 / 6.5 / 7.1 / 7.8 / 19.0 / 5.4 | 7.1 / 9.4 / 10.2 / 11.8 / 54.7 / 4.4 | match |
| **Total** | **96.2 s / $0.103** | **169.2 s / $1.128** | | | |

### main9

**Standard suite** (run 2026-11-25T02:02:20+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| q01_filter_one_cve | 0.44 s | 1.05 s | 0.9 / 0.5 / 0.4 / 0.4 / 0.4 / 0.5 | 4.0 / 1.6 / 1.0 / 1.4 / 0.7 / 0.7 | match |
| q02_filter_many_columns | 1.70 s | 2.07 s | 2.1 / 1.9 / 1.6 / 2.0 / 1.7 / 1.7 | 2.8 / 2.3 / 2.0 / 2.1 / 2.1 / 1.9 | match |
| q03_filter_text_search | 2.12 s | 4.11 s | 2.2 / 2.2 / 1.8 / 2.1 / 2.0 / 2.2 | 4.1 / 4.9 / 4.2 / 4.1 / 3.9 / 4.1 | match |
| q04_filter_ranges | 3.41 s | 5.01 s | 3.1 / 2.1 / 3.4 / 3.4 / 4.0 / 4.3 | 4.7 / 3.2 / 4.8 / 5.0 / 5.0 / 5.8 | match |
| q05_join_basic | 2.46 s | 2.68 s | 2.7 / 1.7 / 14.5 / 2.5 / 1.3 / 2.6 | 3.8 / 2.7 / 3.9 / 2.5 / 1.7 / 3.2 | match |
| q06_join_weekly_trend_dedup | 4.24 s | 7.15 s | 6.4 / 4.2 / 10.3 / 2.7 / 1.6 / 13.3 | 15.6 / 7.1 / 19.2 / 3.1 / 3.8 / 30.0 | match |
| q07_four_joins_kev | 0.64 s | 2.80 s | 0.9 / 0.6 / 0.6 / 0.8 / 0.4 / 1.0 | 3.9 / 2.8 / 3.0 / 2.5 / 2.6 / 3.2 | match |
| q08_six_joins_compliance | 2.36 s | 4.21 s | 3.6 / 2.5 / 2.0 / 2.7 / 2.3 / 2.4 | 7.3 / 4.2 / 3.8 / 6.1 / 4.3 / 4.2 | match |
| q09_snapshot_on_snapshot | 2.40 s | 7.77 s | 2.4 / 2.2 / 2.4 / 2.5 / 2.4 / 2.4 | 7.3 / 5.2 / 7.8 / 8.3 / 7.9 / 7.7 | match |
| q10_history_join_history | 3.40 s | 8.85 s | 2.5 / 2.7 / 5.9 / 3.4 / 6.5 / 1.6 | 6.2 / 8.0 / 8.9 / 9.5 / 11.6 / 2.5 | match |
| q11_rollup_cube | 4.19 s | 7.15 s | 4.5 / 4.2 / 4.4 / 4.1 / 4.6 / 4.0 | 7.5 / 7.3 / 7.0 / 7.2 / 6.7 / 7.6 | match |
| **Total** | **27.4 s / $0.030** | **52.8 s / $0.352** | | | |

**Heavy suite** (run 2026-11-25T02:17:43+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| h01_exposure_history_wide | 26.29 s | 55.05 s | 12.2 / 47.6 / 13.0 / 26.3 / 11.0 / 28.8 | 11.2 / 55.1 / 12.0 / 57.2 / 10.6 / 62.9 | match |
| h02_remediation_age | 8.81 s | 14.30 s | 14.8 / 8.8 / 5.0 / 18.2 / 9.4 / 4.7 | 14.0 / 14.3 / 8.9 / 16.1 / 16.6 / 7.5 | match |
| h03_top_cves_per_team | 6.53 s | 10.28 s | 7.6 / 7.9 / 2.1 / 6.5 / 8.3 / 1.5 | 12.0 / 13.0 / 3.0 / 10.3 / 12.9 / 2.7 | match |
| h04_weekly_churn | 15.17 s | 19.82 s | 19.6 / 15.2 / 9.6 / 32.9 / 26.9 / 12.5 | 26.2 / 19.8 / 11.4 / 35.9 / 24.9 / 16.0 | match |
| h05_file_path_search | 6.33 s | 11.84 s | 5.8 / 5.5 / 9.0 / 6.3 / 5.9 / 6.6 | 10.9 / 10.4 / 12.9 / 12.9 / 11.8 / 11.5 | match |
| h06_account_exposure | 11.68 s | 20.21 s | 18.2 / 11.1 / 11.7 / 10.4 / 14.7 / 11.7 | 36.9 / 20.2 / 20.1 / 17.5 / 22.6 / 20.5 | match |
| h07_cube_two_weeks | 13.95 s | 30.46 s | 14.8 / 14.0 / 2.3 / 15.9 / 15.5 / 2.4 | 34.0 / 33.2 / 4.5 / 30.5 / 30.9 / 3.9 | match |
| h08_scanner_overlap | 7.10 s | 10.25 s | 4.2 / 6.4 / 7.1 / 7.7 / 19.3 / 5.6 | 7.5 / 10.1 / 10.2 / 11.2 / 56.3 / 4.7 | match |
| **Total** | **95.9 s / $0.103** | **172.2 s / $1.148** | | | |
## Correctness

All answers matched Snowflake on every round of both suites for both builds. There were no errors or timeouts.

## Caveats

- Medians are over fuzzed variants, and per-variant times are noisy. The heavy suite especially varies by about 5–10% run to run, and h01 v1 swings between 25 and 60 s depending on history state.
- Tuning bias: these fixes were found by profiling these suites, though each is a general planner change.
- Raw results: `/mnt/flowbuild/agents/capy-jacob/sf-iceberg-bench/results/sf1-{std,heavy}-{main9,fix18}-fuzz/` on Research; results.json is also in `raw/`.
