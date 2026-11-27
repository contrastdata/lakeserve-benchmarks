# sf1 Snowflake Large vs Lakeserve main8, fuzzed standard and heavy suites (2026-11-25)

Thread EMBB-104, asked for by EMBB-112/EMBB-113 for Jacob. **Question:** do the main changes after fix17 help or hurt on the sf1 suites, and did the earlier fixes overfit?

## Setup

- **Hardware and topology.** Lakeserve runs as an AWS cluster ("sfbench", us-west-2) of one m8gd.large coordinator plus four m8gd.4xlarge workers, priced at $3.87/h. Snowflake runs on a Large warehouse `BENCH_L` in account `eqyggmt-xdb37115`, priced at $24/h (8 credits/h × $3). Cost per query is the median time multiplied by the hourly price.
- **Dataset.** Synthetic security-findings data at sf1: 4 B findings rows, 100 M assets, plus asset_snapshots, vulnerabilities, cloud_accounts, teams and scanners. Snowflake reads native tables `CONTRAST_BENCH.PUBLIC.SF1_*`. Lakeserve reads Iceberg tables in Glue namespace `glue.lakeserve_sfbench`, with data under `s3://lakeserve-bench-289473115160-usw2/snowflake-iceberg/`.
- **Suites.** `benchmarks/snowflake-iceberg` in embrasureai/embrasure: the standard suite (`queries/`, 11 queries) and the heavy suite (`queries-heavy/`, 8 queries). The kit is uncommitted in Jacob's worktree on Research.
- **Protocol.** `bench.py run --engines lakeserve,snowflake --runs 5 --fuzz`. Both engines run in parallel on the same variants. Round 0 runs variant 0 (the query file's own literals) and is reported as "first"; it is not a cold run. Rounds 1–5 run fuzz variants 1–5, and the median is taken over those five, so the median compares different literals on each round, the same for both engines.
- **Caches.** Snowflake has `USE_CACHED_RESULT=FALSE`. Lakeserve has `SET lakeserve.reuse.enabled = false` (no whole-result reuse). The page, metadata, SSD and cardinality-history caches stay warm, so this is the warm end-to-end protocol without result caching. The cluster was freshly deployed before the standard suite ran.
- **Load.** Nothing else ran on the cluster. The benchmark driver ran on Research.

## Builds

- **Lakeserve main8:** lakeserve `4de9e591e6ac9a619adbd1b36277ee63c3d6ae6a` (origin/main at #325, with #319, #278, #321, #314 and #324). **It does not contain #318**: #318 merged as `27ab1de0`, the commit just after #325. DataFusion fork `70af10d5214957fd6a673ea5fceb9bac642cc26f` (#114) and arrow-rs fork `7d1954ae4e063c12ce189c8600d9df315e6a89b2` (#10). Built with the `fast-release` profile. Binary sha256 `ebc773a1906152c822a16f92a51397d32f351d41e8f8ae90e062184173875065`, at `/mnt/flowbuild/agents/capy-jacob/lsfix2/bin/lakeserve-main8`.
- **Compared with:** fix17 (record `2026-11-25-sf1-fuzzed-fix17.md`).
- **Snowflake:** version 10.42.104.

## Results

**Standard suite** (run 2026-11-25T01:20:03+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| q01_filter_one_cve | 0.48 s | 1.41 s | 0.9 / 0.5 / 0.6 / 0.4 / 0.4 / 0.5 | 3.1 / 1.1 / 1.6 / 1.4 / 1.7 / 0.6 | match |
| q02_filter_many_columns | 1.66 s | 2.11 s | 1.7 / 1.8 / 1.6 / 1.9 / 1.7 / 1.7 | 2.6 / 2.0 / 2.6 / 2.0 / 2.1 / 2.1 | match |
| q03_filter_text_search | 2.05 s | 4.03 s | 2.3 / 2.3 / 1.9 / 2.1 / 1.9 / 2.2 | 4.1 / 3.7 / 4.0 / 4.0 / 3.9 / 4.7 | match |
| q04_filter_ranges | 3.64 s | 4.90 s | 3.1 / 2.1 / 3.6 / 3.3 / 4.1 / 4.4 | 4.4 / 2.8 / 4.8 / 4.9 / 5.2 / 5.6 | match |
| q05_join_basic | 2.36 s | 2.49 s | 2.7 / 1.8 / 15.1 / 2.4 / 1.3 / 2.6 | 3.4 / 2.1 / 3.9 / 2.5 / 1.8 / 2.8 | match |
| q06_join_weekly_trend_dedup | 4.29 s | 7.04 s | 6.8 / 4.3 / 10.2 / 2.8 / 1.7 / 13.9 | 13.9 / 7.0 / 18.8 / 3.4 / 3.7 / 29.6 | match |
| q07_four_joins_kev | 0.63 s | 2.82 s | 0.8 / 0.6 / 0.6 / 0.9 / 0.4 / 1.0 | 3.9 / 2.5 / 2.8 / 2.9 / 1.9 / 2.9 | match |
| q08_six_joins_compliance | 2.21 s | 3.73 s | 3.7 / 2.7 / 2.2 / 2.8 / 2.2 / 2.2 | 6.7 / 4.1 / 3.7 / 6.0 / 3.7 / 3.5 | match |
| q09_snapshot_on_snapshot | 2.50 s | 7.16 s | 2.6 / 2.2 / 2.5 / 2.6 / 2.5 / 2.5 | 7.7 / 5.3 / 7.7 / 7.5 / 7.2 / 6.2 | match |
| q10_history_join_history | 3.23 s | 8.76 s | 2.6 / 2.8 / 6.2 / 3.2 / 6.6 / 1.6 | 7.0 / 8.1 / 9.4 / 8.8 / 10.7 / 2.8 | match |
| q11_rollup_cube | 4.52 s | 7.04 s | 4.6 / 4.6 / 4.5 / 4.5 / 4.6 / 4.4 | 7.4 / 7.0 / 7.9 / 7.3 / 6.9 / 7.0 | match |
| **Total** | **27.6 s / $0.030** | **51.5 s / $0.343** | | | |

**Heavy suite** (run 2026-11-25T01:34:48+00:00): median of 5 fuzzed rounds; per-variant times are v0 (untimed, the query file's own literals), then v1–v5.

| Query | Lakeserve median | Snowflake median | Lakeserve v0–v5 (s) | Snowflake v0–v5 (s) | Answers |
|---|---:|---:|---|---|---|
| h01_exposure_history_wide | 26.53 s | 50.67 s | 12.0 / 47.0 / 13.0 / 26.5 / 11.0 / 28.6 | 10.5 / 50.7 / 11.6 / 54.7 / 10.2 / 61.1 | match |
| h02_remediation_age | 16.92 s | 13.13 s | 15.1 / 22.0 / 5.4 / 21.4 / 9.4 / 16.9 | 12.5 / 13.1 / 8.8 / 15.7 / 16.6 / 7.7 | match |
| h03_top_cves_per_team | 6.93 s | 10.19 s | 7.7 / 8.5 / 1.9 / 6.9 / 8.8 / 1.5 | 12.1 / 12.6 / 3.1 / 10.2 / 12.7 / 2.8 | match |
| h04_weekly_churn | 15.08 s | 19.43 s | 19.7 / 15.1 / 9.6 / 29.6 / 24.7 / 12.8 | 25.2 / 19.4 / 11.5 / 33.7 / 23.9 / 15.4 | match |
| h05_file_path_search | 6.17 s | 11.18 s | 5.8 / 5.3 / 9.2 / 6.1 / 6.3 / 6.2 | 10.4 / 9.9 / 12.2 / 12.2 / 11.2 / 11.1 | match |
| h06_account_exposure | 11.43 s | 18.51 s | 18.3 / 10.9 / 11.4 / 10.3 / 14.6 / 11.8 | 34.7 / 17.9 / 18.5 / 16.2 / 22.7 / 20.1 | match |
| h07_cube_two_weeks | 13.45 s | 29.76 s | 15.4 / 13.5 / 2.2 / 15.7 / 15.6 / 2.3 | 32.4 / 31.8 / 4.1 / 30.0 / 29.8 / 3.8 | match |
| h08_scanner_overlap | 7.07 s | 9.96 s | 4.2 / 6.4 / 7.1 / 7.6 / 18.7 / 5.5 | 7.1 / 8.9 / 10.0 / 11.5 / 56.0 / 4.4 | match |
| **Total** | **103.6 s / $0.111** | **162.8 s / $1.085** | | | |

**Against fix17.** The standard suite totals 27.6 s on both builds, against Snowflake's 51.5 s. The heavy suite totals 103.6 s on main8 and 97.0 s on fix17, against Snowflake's 162.8 s. Lakeserve cost $0.030 on the standard suite and $0.111 on the heavy suite; Snowflake cost $0.343 and $1.085.

Regressions of more than 5% from fix17:
- **h02 +92%** (8.81 → 16.92 s median). v1 went from 8.8 to 22.0 s and v5 from 4.8 to 16.9 s, and both reproduce on five reruns each (v1 20.7–21.9 s, v5 16.4–17.4 s). The cause is the missing #318, not a newer change. Without #318 the inner (asset_id, vuln_id) aggregate shuffles by both keys and then reshuffles by asset_id for the join, so the join's runtime filter only reaches the post-aggregate exchange. The 541 M-row FinalPartitioned aggregate then runs unfiltered, at 130–155 s of CPU per worker.
- **q06 +13%** (3.78 → 4.29 s). This is in variant noise: v3 got slower by 1 s and v4 faster by 1.3 s.

Improvements: h07 −11%, q07 −21%, q02 −7%. h04 v3 dropped from 45.6 to 29.6 s and now beats Snowflake (33.7 s). q05 v2 is unchanged at 15.1 s.

## Correctness

All answers matched Snowflake on every round of both suites. There were no errors or timeouts.

## Caveats

- main8 is not a superset of fix17, because it lacks #318, so it does not answer whether the newest main regressed. A rerun on main at or after `27ab1de0` does.
- q05 v2's 15 s is a planner experiment, not a steady state. On the 4th run of a query fingerprint (and every 32nd run after that), Lakeserve plans without its cardinality history to check that the history still helps. Without history, `NOT internet_exposed` gets DataFusion's 20% default, which underestimates prod's non-exposed assets at 9.2 M (126 MB, actually 38.7 M), so the plan broadcasts them. Steady-state q05 v2 runs in 2.2–2.4 s. A fix (boolean predicate estimates) is in progress in EMBB-104.
- Tuning bias and heavy-suite noise as in the fix17 record. Raw results: `/mnt/flowbuild/agents/capy-jacob/sf-iceberg-bench/results/sf1-{std,heavy}-main8-fuzz/` on Research; results.json is also in `raw/`.
