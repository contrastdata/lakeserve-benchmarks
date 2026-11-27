# sf1 h02 many-group COUNT(DISTINCT) in cluster mode, and suites with stacked-aggregate single exchange (dg2) vs main11

Thread EMBB-104 (subagent "Many-group count(DISTINCT) in cluster mode (h02)"), 2026-11-25.

## Questions
1. On main11, what do h02 and h08 cost under the three plans: accumulators (the automatic default), the two-stage rewrite with two exchanges, and the rewrite with one exchange (new rule)?
2. Does build dg2 (main11 + stacked-aggregate single exchange) regress any query in the warm or fuzzed std/heavy suites?

## Builds
- **main11**: contrastdata/lakeserve origin/main 666b1a0d, DataFusion fork 1ef2343, arrow-rs fork 7d1954a, profile fast-release.
- **dg1**: main11 + the stacked-aggregate rule in `NarrowAggregatePartitioning` + an automatic-policy change that chose the rewrite for many small groups (the policy change was dropped after measurement).
- **dg2**: main11 + the stacked-aggregate rule only = branch `capy/distinct-many-groups` commit 2db8b049. Same forks and profile.

## Setup
- Cluster sfbench: m8gd.large coordinator and 4x m8gd.4xlarge workers, us-west-2. Price $3.87/h.
- Data: sf1 Iceberg tables in Glue database lakeserve_sfbench (findings about 4B rows).
- `lakeserve.reuse.enabled = false` everywhere. Experiments ran under cluster.lock, with no other query running on the cluster.
- Single-query runs use lsraw.py on the unfuzzed text: one warm-up, then 3 timed runs. Suites use bench.py with 5 timed rounds, reporting the median; `--fuzz` is used for the fuzzed suites.

## h02 / h08 single-query A/B (seconds, timed runs after warm-up)
| Plan | h02 | h08 |
|---|---|---|
| main11 default (accumulators, 1 exchange via #318) | 11.21, 11.23, 11.15 | 3.68, 3.69 |
| main11 rewrite forced (2 exchanges) | 14.24, 13.94, 13.77 | — |
| dg1 default (rewrite, 1 exchange) | 11.44, 11.35, 11.27 | 3.75, 3.63 |
| dg1 accumulators forced | 11.35, 11.21, 11.25 | — |
| dg2 default (accumulators) | 11.51, 11.21, 11.00 | — |

EXPLAIN ANALYZE of h02, final-aggregate elapsed_compute per worker:
- accumulators: 69–84 s;
- rewrite with 2 exchanges: inner 55–63 s plus outer 44–56 s;
- rewrite with 1 exchange: inner 55–63 s plus outer 35–45 s, which is about 25% more CPU than the accumulators at the same wall time.

The main10 accumulator took 110–190 s for the same stage (logs/an-h02-main10.txt).

Conclusion:
- The single exchange cuts the forced rewrite from 13.9 s to 11.3 s.
- The automatic policy should keep the accumulators for many groups: the rewrite only adds CPU.
- h02 on main11 (11.2 s) is already below Snowflake Large (12.4 s).

## Suites, dg2 vs main11 (median of 5)
Baselines: results/sf1-heavy-main11-warm2, sf1-std-main11-warm, sf1-heavy-main11-fuzz, sf1-std-main11-fuzz. The dg2 runs are in results/sf1-{heavy,std}-dg2-{warm,fuzz}, under /mnt/flowbuild/agents/capy-jacob/sf-iceberg-bench/.

| Suite | main11 total | dg2 total |
|---|---|---|
| heavy warm | 86.19 s | 84.02 s (-2.5%) |
| std warm | 27.61 s | 27.18 s (-1.6%) |
| heavy fuzz | 87.08 s | 87.55 s (+0.5%) |
| std fuzz | 26.91 s | 26.36 s (-2.0%) |

Per query (main11 → dg2):
- **heavy warm:** h01 11.87→12.13, h02 11.28→10.80, h03 7.03→6.82, h04 15.03→14.49, h05 6.20→6.11, h06 19.90→19.29, h07 11.12→10.78, h08 3.76→3.60.
- **std warm:** q01 0.28→0.28, q02 1.76→1.72, q03 1.72→1.69, q04 3.20→3.12, q05 2.60→2.54, q06 6.02→5.80, q07 0.61→0.63, q08 3.04→2.94, q09 2.48→2.38, q10 2.44→2.44, q11 3.46→3.64.
- **heavy fuzz:** h01 25.51→25.43, h02 8.26→8.15, h03 6.38→6.31, h04 11.50→11.96, h05 6.45→6.46, h06 12.37→12.52, h07 10.69→10.72, h08 5.92→6.00.
- **std fuzz:** q01 0.46→0.47, q02 1.80→1.82, q03 2.02→1.98, q04 3.94→3.81, q05 2.52→2.43, q06 3.67→3.60, q07 0.66→0.65, q08 2.39→2.43, q09 2.44→2.40, q10 3.39→3.22, q11 3.62→3.55.

All answers match. There were no errors or timeouts.

## Caveats
- With the automatic policy unchanged, the new rule does not fire on any suite query, so the default plans match main11. Every difference above is noise; the largest are q11 warm +5% and h04 fuzz +4%, both within run-to-run spread.
- main11 and dg2 ran about an hour apart on the same cluster.
- The first main11 heavy warm run (results/sf1-heavy-main11-warm) hit connection errors from a concurrent build switch. Use warm2 instead.
