# TPC-DS SF100: coordinator-collected join build sides cut into stages (fix1) vs main14

Thread EMBB-113, 2026-11-26. Follows [the SF100 ladder](2026-11-26-tpcds-sf100-ladder-lakeserve-clickhouse.md), which found q28 and q88 coordinator-bound (about 8 s at every worker count, with the coordinator using 63 CPU-seconds against 1-5 per worker).

## Question

Does cutting the build sides of CrossJoin and CollectLeft joins into their own stages remove the coordinator bottleneck on q28/q88/q90/q44 without changing any answer or slowing any other statement?

## Builds

| Name | Lakeserve (contrastdata/lakeserve) | DataFusion fork | arrow-rs fork | Profile | sha256 of binary |
|---|---|---|---|---|---|
| main14 | e93bfb87 (main, #366) | as pinned by e93bfb87 | as pinned by e93bfb87 | fast-release, aarch64 | e46587cb15f213f99f147ceb997d75eba94a463632e2d851507efe45a9050507 |
| fix1 | e93bfb87 + 2bb9d68d (branch capy/stage-coordinator-builds) | same | same | fast-release, aarch64 | a94baa283d5a4f7b1af830d811c17e13e4a24382b0ae75d8e654d42c98c57bae |

The change: `StagePlanner::cut` and `replicated_scans` (crates/lakeserve-distributed/src/planner/mod.rs) skipped child 0 of every join with `collects_left`, so a collected build side over table files executed inside the coordinator. Both now walk every child.

## Hardware and setup

- Cluster lakeserve-tpcdsbench, us-west-2a: coordinator m8gd.xlarge, **15** m8gd.4xlarge spot workers. Worker 6 was evicted by AWS at 04:08 UTC, before this A/B, so both builds ran on the same 15 workers. The A/B is like-for-like; the absolute numbers are not the 16-worker ladder numbers.
- Client m8gd.xlarge in the same subnet, Spark Connect. Data: Iceberg in Glue `lakeserve_tpcds_bench_sf100` (s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg).
- Builds switched with `cluster.sh use <name>`, which waits until every node reports the build's sha256. Each switch restarts every node.
- Caching as in the ladder: `lakeserve.reuse.rows = false` (no complete-result reuse); block cache and join-build reuse on.

## Protocol

1. **Ladder**, once per build, in the order main14 then fix1: cold (every node restarted, block cache and OS page cache dropped, one pass of the qualification seed), warm (3 more passes, min of 3), fuzz (one pass each of dsqgen seeds 11, 23, 37, 59). 824 statement runs per build.
2. **Repeat**: the ladder showed a few small statements slower on fix1 from single samples (fuzz q66 0.26 → 0.50 s, cold q15 0.18 → 0.58 s, and others). Those 14 queries plus q28/q88/q90 as controls, over all 5 seeds, 4 passes per build with pass 0 discarded, in two interleaved rounds (main14, fix1, main14, fix1). Statistic: median of 6.

## Results

Ladder (103 qualification statements, 412 fuzzed):

| Phase | main14 geomean | fix1 geomean | main14 sum | fix1 sum |
|---|---|---|---|---|
| cold | 0.336 s | 0.310 s | 74.1 s | 52.1 s |
| warm (min of 3) | 0.178 s | 0.161 s | 47.7 s | 31.1 s |
| fuzz | 0.211 s | 0.186 s | 221.8 s | 142.1 s |

Target statements (qualification seed):

| Query | cold main14 → fix1 | warm main14 → fix1 |
|---|---|---|
| q28 | 10.62 → 0.59 s | 7.39 → 0.27 s |
| q88 | 9.67 → 0.32 s | 8.23 → 0.32 s |
| q44 | 3.30 → 0.15 s | 1.74 → 0.13 s |
| q90 | 0.49 → 0.14 s | 0.30 → 0.05 s |
| q61 | 0.05 → 0.07 s | 0.05 → 0.06 s |

Fuzzed seeds show the same: q28 7.7-10.2 → 0.29-0.30 s, q88 8.2-9.2 → 0.32-0.33 s, 37/q61 4.68 → 0.14 s.

Repeat of the suspects (90 statement/seed pairs, median of 6): the single-sample slowdowns do not reproduce. The worst ratios are 59/q69 0.109 → 0.123 s (1.13×) and 59/q93 0.080 → 0.090 s (1.12×), both about 10 ms; every other pair is within 1.08×. Fuzz q66 and cold q15 are not among the slower ones. Warm in the ladder: no statement slower than 1.07×.

Per-statement numbers: [results/reports/2026-11-26-tpcds-sf100-fix1-ab.csv](../results/reports/2026-11-26-tpcds-sf100-fix1-ab.csv) (ladder rows: cold single sample, warm min of 3, fuzz single sample; repeat rows: median of 6).

## Correctness

Every statement in both ladders and the repeat returned the same row digest on main14 and fix1 (0 of 515 pairs differ), and the same digests as main13 (ca6462de) in the SF100 16-worker ladder, which was checked against the DuckDB oracle (507/515 matching; q49/q54 are semantics cases). No errors, no timeouts.

## Caveats

- 15 workers, not 16 (spot eviction), equal for both builds.
- Ladder order was main14 first, fix1 second, not interleaved; the repeat was interleaved and is the regression evidence.
- The test-suite results for the change (new tests/coordinator_inputs.rs fails on main and passes with the fix; lakeserve-distributed tests, clippy and fmt clean) were reported by the subagent that wrote it and are re-checked by CI on the pull request.
