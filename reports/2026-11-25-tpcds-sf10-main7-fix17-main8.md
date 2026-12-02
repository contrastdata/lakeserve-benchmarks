# TPC-DS SF10: Lakeserve main7 vs fix17 vs main8 (single node and local cluster)

Thread EMBB-113. Recorded 2026-11-25.

## Question

Did the four optimizer fixes #299, #307, #313 and #318 change TPC-DS, and did Victor's later multi-node changes help or hurt on a workload neither was tuned on?

## Builds

All three builds are Lakeserve 0.1.8 with the fast-release profile, built by EMBB-104 in `/mnt/flowbuild/agents/capy-jacob/lsfix2`.

| Name | Lakeserve | DataFusion fork | arrow-rs | sha256 (first 16) |
|---|---|---|---|---|
| main7 | main before #298; the exact commit is not recorded (built about 19:20 UTC on 2026-11-24, before #299 merged) | the fork head at that time | the fork head at that time | f393ba8b3ec186cf |
| fix17 | main with #299, #307, #313, #308 and #317, plus #318 (per EMBB-104) | 107a114 | 7d1954a | 50a9438000d5d8ff |
| main8 | 4de9e591 (#325). It has #299, #307 and #313, and Victor's #314, #324, #278, #321, #319 and #325, but **not #318** | 70af10d (#114) | 7d1954a | ebc773a1906152c8 |

## Setup

- **Host:** Research, 16-core Neoverse-V2 with 123 GB RAM. It is shared, with a load average of 10–25 during both phases, from other threads' cargo builds (EMBB-104 ran niced compiles throughout).
- **Data:** TPC-DS SF10, Glue database `lakeserve_tpcds_sf10` (catalog 289473115160, us-west-2), Iceberg on `s3://lakeserve-bench-289473115160-usw2/iceberg`.
- **Queries:** the 99 DataFusion `tests/tpc-ds` queries, which make 103 statements (14, 23, 24 and 39 split into a and b), run through Spark Connect.
- **Topologies:**
  - Single node: one coordinator per build, with `LAKESERVE_MEMORY__FRACTION=0.2` and a 12 GiB disk block cache.
  - Local cluster: a coordinator and 2 workers per build, all on Research, each with `MEMORY__FRACTION=0.15` and a 6 GiB block cache.
- **Protocol:** all builds run side by side. Each statement runs on every build in turn, in one untimed warming pass and then 3 timed passes, with the build order rotating each pass. Reuse is off (`lakeserve.reuse.enabled=false` in the session and `LAKESERVE_SESSION__LAKESERVE__REUSE__ENABLED=false` at startup). The block caches are warm, and the data was already on disk from LAKE-9's runs.
- **Correctness:** every result is hashed, with rows sorted and floats rounded to 9 significant digits, and the hashes are compared across builds and across passes.
- **Cost:** none. This is a local host, so the run is not priced.
- **Harness:** `/mnt/flowbuild/agents/capy-jacob/tpcds-rerun/` (`abn.py`, `start.sh`, `run.sh`).

## Run 1: 2026-11-25 01:14–01:42 UTC

**Correctness:** all 103 statements return identical answers on all three builds, in both topologies, on every pass. There were no errors and no timeouts.

| Topology | Metric | main7 | fix17 | main8 |
|---|---|---:|---:|---:|
| Single node | sum of per-statement medians | 57.9 s | 56.9 s | 55.9 s |
| Single node | sum of per-statement minimums | 47.9 s | 48.0 s | 47.4 s |
| Single node | geomean vs main7 | 1 | 0.969 | 0.963 |
| Single node | server CPU (sum of medians) | 240.6 s | 237.6 s | 239.4 s |
| Cluster (coordinator + 2 workers) | sum of medians | 79.2 s | 78.6 s | 76.6 s |
| Cluster | sum of minimums | 70.4 s | 70.0 s | 69.3 s |
| Cluster | geomean vs main7 | 1 | 1.004 | 0.982 |
| Cluster | CPU, all 3 processes (sum of medians) | 445.7 s | 441.2 s | 416.1 s |

**Notable statements on the cluster** (median / min of 3, in seconds):

| Statement | main7 | fix17 | main8 |
|---|---|---|---|
| 14a | 5.21 / 4.79 | 5.33 / 4.77 | **3.39 / 3.24** |
| 78 | 2.94 / 2.65 | 2.54 / 2.22 | 2.23 / 1.96 |
| 80 | 2.12 | 1.94 | 1.72 |
| 23a | 6.84 / 5.84 | 6.80 / 6.27 | **7.49 / 7.45** |
| 72 | 1.93 / 1.46 | 1.72 / 1.51 | **2.39 / 1.90** |

On single node, every per-statement difference larger than 10% is under 0.25 s in absolute terms, and the minimums agree. For example, q72's minimums are 0.75, 0.82 and 0.76 s, so these differences are host noise.

**Reading:**
- **The four optimizer fixes did not hurt TPC-DS.** fix17 against main7 is flat in both topologies.
- **Victor's changes help on the cluster:** about 7% less CPU, q14a 35% faster, and q78 and q80 faster.
- **Two possible cluster regressions in main8:** q23a (+0.7–1.2 s) and q72 (+0.4–0.7 s). Run 2 rechecks both.

## Caveats

- The host is shared and loaded, so differences under about 10% or 0.2 s per statement are not significant.
- A local cluster on one box tests the distributed planner and exchanges, but not network or real multi-node scale.
- SF10 is the largest TPC-DS set in the Glue catalog.
- main8 lacks #318, so it is not current main. Run 2 adds main9, a pure origin/main fa7de428 build.

## Raw data

Every timed statement of both runs, one node and cluster: `results/statements/2026-11-25-tpcds-sf10-run{1,2}-{single,cluster}.csv` ([results](../results/statements/)), with the server CPU of each (`cpu_s`). abn.py's summaries are `2026-11-25-tpcds-sf10-*.json` in the raw-data release ([raw/MANIFEST.csv](../raw/MANIFEST.csv)). The harness is [harness/abn.py](../harness/abn.py), started by [scripts/tpcds-sf10/](../scripts/tpcds-sf10/) (`start.sh`, `run2.sh`).

## Run 2: 2026-11-25 01:56–02:37 UTC, adding main9 (current main)

**main9:** lakeserve `fa7de428` (origin/main at #327, with #318, #326 and #322), DataFusion fork 70af10d, arrow-rs 7d1954a, fast-release profile, sha256 96b28e84d3ec7ddc. The setup and protocol match run 1, with four builds side by side. The host load average was 11–30, and EMBB-104's niced clippy/test pass ran alongside.

**Correctness:** all 103 statements return identical answers on all four builds, in both topologies, on every pass. There were no errors and no timeouts.

| Topology | Metric | main7 | fix17 | main8 | main9 |
|---|---|---:|---:|---:|---:|
| Single node | sum of medians | 62.7 s | 63.0 s | 64.5 s | 63.2 s |
| Single node | sum of minimums | 52.0 s | 52.3 s | 52.8 s | 52.3 s |
| Single node | geomean vs main7 | 1 | 1.002 | 1.037 | 1.009 |
| Single node | CPU (sum of medians) | 246.0 s | 244.1 s | 244.6 s | 245.2 s |
| Cluster | sum of medians | 65.4 s | 65.4 s | 61.9 s | 66.1 s |
| Cluster | sum of minimums | 54.0 s | 53.0 s | 51.9 s | 53.8 s |
| Cluster | geomean vs main7 | 1 | 0.973 | 0.962 | 1.029 |
| Cluster | CPU, all 3 processes (sum of medians) | 339.4 s | 336.2 s | 316.6 s | 317.9 s |

Wall time on this host swings by up to 2 s on sub-second statements; one pass of q25 ran 1.4–2.9 s on every build at once. So per-statement server CPU is the steadier signal. This table lists the statements whose median CPU differs from main7's by more than 15% and 0.3 s, in either run:

| Build | Single node | Cluster |
|---|---|---|
| fix17 | none | q48 −17% (run 1 only) |
| main8 | q4 +31% (run 1 only) | q14a −36%, q78 −25 to −30%, q47 −23 to −27%, q31 −23 to −30%, q64 −15 to −17%, q29 −34% (run 2), q17 −22% (run 1), q25 +18% (run 2 only) |
| main9 | q11 +15% | q14a −36%, q78 −30%, q47 −26%, q31 −27%, q29 −21% |

**Run 1's q23a and q72 cluster slowdowns for main8 did not reproduce.** In run 2, main8's q23a median is 4.56 s against main7's 4.92 s, and its q72 is 1.30 s against 1.28 s.

## Conclusions

- **The four optimizer fixes (#299, #307, #313, #318) are neutral on TPC-DS SF10:** fix17 against main7 is flat in time and CPU, on both topologies and in both runs. They don't help TPC-DS, and they don't hurt it.
- **Victor's multi-node work (#314, #324 and the rest) cuts cluster CPU by about 6–7%,** with large repeatable cuts on q14a, q78, q47 and q31. Single-node time and CPU don't change.
- **Current main (main9) keeps those cluster CPU gains and returns identical answers.** Its wall-time totals sit inside the host noise, from −3% to +3% against main7.
- No statement regresses in both runs, by time or by CPU.
