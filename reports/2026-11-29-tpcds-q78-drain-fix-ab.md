# TPC-DS q78 drain fix: A/B on a 4-worker cluster (EMBB-113 phase 1), 2026-11-29

**Question.** Does porting apache/datafusion#25312 (ordered partial aggregation materializes completed groups once and emits slices) onto the DataFusion fork fix q78 at SF1000 without slowing or changing anything else in the 16-statement aggregate-heavy set?

## Builds (both `cargo build --locked --profile fast-release -p lakeserve`, same host, same toolchain 1.99.0)

| name | Lakeserve | DataFusion fork | arrow-rs fork | sha256 |
|---|---|---|---|---|
| base `rel-e93bfb87` | main e93bfb87 | `lakeserve` 7473479b | 7d1954ae | b0f761a4e4128da238f44c9191e201966062bbce4ce9e88f0d461a0ebb8d1fb2 |
| fix `fix-e93bfb87` | main e93bfb87 | 7473479b + 919bb6ae (contrastdata/datafusion branch `capy/ordered-partial-emit-once`) | 7d1954ae | a66a5dd3913d175bc95298618a8c0534baf4c0fbb8cc5652a072f1164743b35b |

Binaries: s3://lakeserve-bench-289473115160-usw2/tmp/embb113-q78/bin/{rel,fix}-e93bfb87/. Note: the other stream's s3://…/tmp/embb113-snowflake/main-e93bfb87 build of the same commit has a different sha256 (6ee45d53…), so it was not used as the base.

## Setup

- Cluster embb113-q78, us-west-2, spot: coordinator m8gd.xlarge + 4 x m8gd.4xlarge workers (list $0.23064/h + 4 x $0.92256/h = $3.92/h). Instances i-0c97d8d32ba0ec358 (coordinator), i-075190552353d6a33, i-03e873cc297de3cdd, i-0603b7a695339bf80, i-0fba228c9b4c94073.
- Data: Glue databases lakeserve_tpcds_bench_sf1000 and lakeserve_tpcds_bench_sf100 (Parquet on S3).
- Client: dev box i-00cb7ff9a2b3d9ad4 (m8gd.8xlarge), PySpark Connect, harness abq.py. The fork's and Lakeserve's test suites ran on the same dev box during the first two passes (client load only; the cluster did not share it).
- Settings: `lakeserve.reuse.rows=false` (no result reuse), `enable_migration_aggregate=true` (default), query timeout 600 s.
- Protocol: 3 alternating passes (base, fix, fix, base, base, fix). Each pass first swaps the binary on all 5 nodes (`cluster.sh use` waits until every node reports the expected sha256), then runs the 16 statements at SF1000 twice (rep 0 is a warm-up, rep 1 is measured), the 16 plus q78 at SF100 twice (same), then q78 at SF1000 once. Before and after every pass, all 5 nodes reported the expected sha256 and 4 workers were running (log: ph1ab.log).
- Statistic: median of the 3 measured runs (one per pass). CPU is the sum over the 4 workers of /proc/stat busy CPU-seconds during the query, median.

## Results

SF1000 (seconds; worker CPU-s):

| query | base runs | base median | fix runs | fix median | change |
|---|---|---|---|---|---|
| q78 | 183.5, 186.6, 183.7 | 183.75 (9793) | 22.3, 31.6, 22.3 | 22.32 (1184) | 8.2x faster, CPU -88% |
| q04 | 26.2, 25.2, 26.4 | 26.18 | 25.3, 25.9, 25.1 | 25.34 | -3% |
| q11 | 14.1, 13.3, 13.6 | 13.61 | 13.4, 13.3, 13.5 | 13.43 | -1% |
| q24a | 6.06, 5.54, 2.74 | 5.54 | 5.58, 4.85, 5.36 | 5.36 | -3% |
| q24b | 3.30, 2.97, 3.03 | 3.03 | 2.39, 2.38, 2.72 | 2.39 | -21% |
| q31 | 4.16, 4.20, 4.08 | 4.16 | 4.05, 4.06, 4.52 | 4.06 | -2% |
| q39a | 2.68, 2.59, 2.62 | 2.62 | 0.69, 0.67, 0.68 | 0.68 | 3.9x faster |
| q39b | 2.49, 2.42, 2.39 | 2.42 | 0.46, 0.48, 0.47 | 0.47 | 5.2x faster |
| q42 | 1.25, 0.96, 0.98 | 0.98 | 0.98, 1.10, 1.02 | 1.02 | +4% (+0.04 s) |
| q44 | 31.9, 34.5, 35.1 | 34.52 | 36.6, 35.5, 34.8 | 35.51 | +3% (+1.0 s, low-CPU noisy query) |
| q49 | 3.72, 3.66, 3.67 | 3.67 | 3.42, 3.48, 3.69 | 3.48 | -5% |
| q52 | 1.45, 1.46, 1.44 | 1.45 | 1.48, 1.38, 1.53 | 1.48 | +2% |
| q64 | 9.61, 9.41, 9.37 | 9.41 | 9.71, 8.56, 9.64 | 9.64 | +2% |
| q66 | 1.21, 1.36, 1.27 | 1.27 | 1.36, 1.15, 1.42 | 1.36 | +7% (+0.09 s) |
| q74 | 9.13, 8.99, 9.68 | 9.13 | 8.98, 10.87, 9.00 | 9.00 | -1% |
| q75 | 111.7, 104.5, 50.9 | 104.51 | 105.9, 50.8, 105.9 | 105.86 | +1%; bimodal (51 s or 105 s) on both builds |
| q76 | 2.81, 3.10, 2.91 | 2.91 | 2.83, 3.22, 2.91 | 2.91 | 0% |

SF100 (seconds):

| query | base median | fix median | change |
|---|---|---|---|
| q78 | 3.32 | 1.40 | 2.4x faster |
| q39a | 1.02 | 0.29 | 3.5x faster |
| q39b | 0.98 | 0.30 | 3.3x faster |
| q04 | 2.67 | 2.64 | -1% |
| q11 | 1.67 | 1.63 | -2% |
| q24a | 0.37 | 0.40 | +8% (+0.03 s) |
| q24b | 0.30 | 0.25 | -17% |
| q31 | 0.53 | 0.53 | 0% |
| q42 | 0.13 | 0.13 | 0% |
| q44 | 1.72 | 1.74 | +1% |
| q49 | 0.26 | 0.26 | 0% |
| q52 | 0.13 | 0.13 | 0% |
| q64 | 1.09 | 1.17 | +7% (+0.08 s) |
| q66 | 0.16 | 0.17 | +4% |
| q74 | 0.87 | 0.90 | +3% |
| q75 | 3.25 | 3.25 | 0% |
| q76 | 0.23 | 0.21 | -9% |

No statement is slower by more than 10% and more than 0.25 s at either scale factor.

## Correctness

- Every statement returned the same answer (same digest) in every run of both builds, at both scale factors.
- SF1000: the digests are identical to this stream's earlier runs on 2026-11-28 (prof and E2 builds), which were checked against the oracles: matching duckdb_nl except q74 and q76 (match the NULLS FIRST oracle duckdb_sp), q49 (the known decimal-division difference), and q75 (an empty answer, digest da39a3ee…, as before). q78 matches the oracle.
- SF100 (compare.py): 15 of 16 identical to duckdb_sp; q49 differs by the known decimal rounding. q78 matches. The base is identical.
- No errors or timeouts.

## Caveats

- q78 ran slower on both builds than in the 2026-11-28 runs (base 184 s vs 140 s, fix 22 s vs E2's 15 s), probably because it ran right after 33 other statements on different spot hosts. The base/fix ratio (8.2x) is the comparable number. The fix's second q78 run (31.6 s) is an outlier.
- q75 is bimodal on both builds (about 51 s or about 105 s) and was not investigated here.
- q44 runs about 35 s but uses little CPU; it is noisy.
- The 3 measured runs come from 3 separate binary swaps, so each pass restarted the servers. Rep 0 of each pass (the warm-up) is in the raw file but not in the medians.

Every run, warm-ups included: [results/reports/2026-11-29-tpcds-q78-drain-fix-ab.csv](../results/reports/2026-11-29-tpcds-q78-drain-fix-ab.csv).
