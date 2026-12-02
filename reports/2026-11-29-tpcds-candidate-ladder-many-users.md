# TPC-DS SF100 + SF1000 ladder and many users on the candidate Lakeserve (main + #367 + #368, DataFusion fork #126), 4/8/16 workers (EMBB-113)

Thread EMBB-113, stream "lakeserve", 2026-11-29 07:48–12:31 UTC.

## Question

How does the candidate build (everything currently proposed: coordinator builds cut into stages, union branches exchanged on the workers, and the q78 ordered-aggregate drain fix) run the published TPC-DS ladder and many-users mix, compared with the published fix1 numbers and with current main? Are all its answers still right?

## Builds

| Name | Lakeserve (contrastdata/lakeserve) | DataFusion fork | arrow-rs fork | Profile | Binary sha256 |
|---|---|---|---|---|---|
| **candidate** | d096787403a1 (lakeserve#368 head, branch capy/union-to-workers; stacked on #367 head 2bb9d68d, contains origin/main e93bfb87) | 919bb6aee946 (contrastdata/datafusion#126 head = branch lakeserve 7473479b + one commit, the port of apache/datafusion#25312) | 7d1954ae4e06 (branch lakeserve, as main pins it) | fast-release, aarch64, Rust 1.99.0 | 09d8decfb2a9acd3de57dceace84789f7374ee6ed3afd309c741530ac6207494 |
| fix1 (published) | e93bfb87 + 2bb9d68d (#367) | 7473479b | 7d1954ae | fast-release | a94baa283d5a4f7b1af830d811c17e13e4a24382b0ae75d8e654d42c98c57bae |
| main (cold-fairness record) | e93bfb87 | 7473479b | 7d1954ae | fast-release | 6ee45d532163cb7101f55be2149aebf292de6c42087a3ef4c3b0fcbb50b97932 |

- origin/main was e93bfb87 at the start (07:48 UTC) and still at the end (12:30 UTC).
- Built with `cargo build --locked --profile fast-release -p lakeserve` on the dev box i-00cb7ff9a2b3d9ad4 (m8gd.8xlarge), from `git archive` of the three exact commits placed side by side (lakeserve/, datafusion/, arrow-rs/), as Cargo.toml's path dependencies expect.
- Published at `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-candidate/d0967874/lakeserve` (+ `.sha256`).
- Sanity before benchmarking: `cargo test --locked -j 3 -p lakeserve-distributed` passed (412 tests, 0 failed). On the cluster, EXPLAIN of q75 and q05 at SF100 and SF1000 shows `PartitionedUnionExec` under `Placement: fan_out(4), full`, so the union is exchanged on the workers. q78 keeps its ordered partial aggregation (`ordering_mode=PartiallySorted`); the drain fix itself is not visible in a plan, so it was confirmed by timing (q78 SF100 warm 1.14 s against 2.45 s on fix1, q39a 0.29 s against 0.93 s) and by the oracle answers.
- Every node reported the expected sha256 (checked with sha256sum on each node, not only the sync status) before every rung, BI run and repeat round.

## Hardware, data, settings

- **Cluster** `embb113-lakeserve`, us-west-2: coordinator m8gd.xlarge (on-demand) + m8gd.4xlarge workers (Spot), block cache on NVMe at 60% of the volume. Priced as published: 4w $3.92/h, 8w $7.61/h, 16w $15.00/h (on-demand list incl. coordinator).
- **Client:** m8gd.xlarge in the same subnet, Spark Connect, one statement at a time (ladder) or N sessions (BI).
- **Data:** Glue `lakeserve_tpcds_bench_sf100` / `_sf1000`, Iceberg v2 at s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/.
- **Statements:** published `queries/lakeserve` sets: qual (103 statements) and dsqgen seeds 11/23/37/59 (SF100) or 11/23 (SF1000). "94" = the statements ClickHouse also answers (the published geomean set). Timeout 900 s (SF100), 1800 s (SF1000).
- **Caches:** `lakeserve.reuse.rows=false` on every session (no whole-result reuse); block cache and join-build reuse as shipped. The reuse-off control pass sets `lakeserve.reuse.enabled=false` (no cross-query reuse of any kind).
- **Sequence:** 4 workers (SF1000 rung, SF100 rung, BI SF100, BI SF1000, repeats) → grow to 8 (SF1000, SF100) → grow to 16 (SF1000, SF100, BI SF100, BI SF1000, repeats) → shrink to 8 (repeats). Same order as the published fix1 ladder (4 → 8 → 16, SF1000 before SF100 at each size).

## Protocol per rung (rung.sh)

1. **S3-cold ("first read from S3"):** stop every node, wipe the block cache, drop the OS page cache, start, one qual pass. This is the published "cold".
2. **Warm:** 3 passes (SF100, median) or 2 passes (SF1000, mean = median of 2).
3. **Fuzz:** one pass of each seed, same processes, caches warm (as published).
4. **NVMe-cold ("cold, data on local disk"):** stop every node, keep the block cache, drop the OS page cache, start, one qual pass. The block cache was filled by steps 1–3.
5. **4 workers only:** one warm pass with `reuse.enabled=false`.

S3 GET counters (`lakeserve_object_store_get_*`, below every cache) and block-cache counters were scraped from every node right before and after each timed step. The worker count was checked before and after every rung, BI run and repeat round.

## Results: typical query, whole suite, cost (seconds; geomean over 94 / over 103; suite = sum of all 103)

**Warm**

| | candidate geo 94 / 103 | candidate suite | fix1 (published) geo 94 / 103 | fix1 suite | change, geo 94 | change, suite | cost per suite candidate / fix1 |
|---|--:|--:|--:|--:|--:|--:|--:|
| SF1000 4w | **1.842** / 1.967 | 457.9 | 2.081 / 2.242 | 672.6 | −11% | −32% | $0.50 / $0.73 |
| SF1000 8w | **1.073** / 1.131 | 243.4 | 1.182 / 1.268 | 354.6 | −9% | −31% | $0.51 / $0.75 |
| SF1000 16w | **0.643** / 0.681 | 143.3 | 0.706 / 0.763 | 225.8 | −9% | −37% | $0.60 / $0.94 |
| SF100 4w | **0.253** / 0.267 | 51.1 | 0.275 / 0.293 | 60.2 | −8% | −15% | $0.056 / $0.066 |
| SF100 8w | **0.183** / 0.192 | 33.5 | 0.192 / 0.204 | 40.0 | −5% | −16% | $0.071 / $0.085 |
| SF100 16w | **0.150** / 0.157 | 25.7 | 0.151 / 0.161 | 30.3 | −1% | −15% | $0.107 / $0.126 |

Against current main (4 workers, warm, from the 2026-11-28 cold-fairness record): SF1000 2.435 / 2.576, suite 949.1 s; SF100 0.289 / 0.305, suite 73.1 s. The candidate is 24% (SF1000) and 12% (SF100) faster on the typical query and runs the suite 2.1× and 1.4× faster. The same record's fix1 warm (same binary as published, a second sample) was 2.053 (SF1000) and 0.264 (SF100), so the candidate's gain over fix1 is 10% and 4% on that sample.

**Fuzzed (no statement repeated; 188 statements at SF1000, 376 at SF100 in the 94-set)**

| | candidate geo 94 / all | candidate sum all | fix1 geo 94 / all | fix1 sum all |
|---|--:|--:|--:|--:|
| SF1000 4w | 1.907 / 2.029 | 954.4 | 2.138 / 2.299 | 1379.1 |
| SF1000 8w | 1.109 / 1.170 | 512.0 | 1.195 / 1.282 | 725.2 |
| SF1000 16w | 0.676 / 0.718 | 299.8 | 0.752 / 0.816 | 477.2 |
| SF100 4w | 0.264 / 0.276 | 213.6 | 0.291 / 0.308 | 250.3 |
| SF100 8w | 0.196 / 0.205 | 143.8 | 0.207 / 0.220 | 170.4 |
| SF100 16w | 0.161 / 0.169 | 110.8 | 0.166 / 0.177 | 132.3 |

**Cold, first read from S3 (single pass)** and **cold, data on local disk (single pass)**

| | S3-cold geo 94 / 103 | S3-cold suite | NVMe-cold geo 94 / 103 | NVMe-cold suite | fix1 S3-cold published / 2026-11-28 | fix1 NVMe-cold 2026-11-28 | main S3 / NVMe cold 2026-11-28 |
|---|--:|--:|--:|--:|--:|--:|--:|
| SF1000 4w | 2.101 / 2.208 | 464.7 | 1.895 / 2.007 | 455.6 | 2.381 / 2.312 | 2.112 | 2.736 / 2.497 |
| SF1000 8w | 1.242 / 1.294 | 260.1 | 1.118 / 1.172 | 245.5 | 1.404 / – | – | – |
| SF1000 16w | 0.856 / 0.890 | 163.2 | 0.710 / 0.745 | 148.0 | 0.948 / – | – | – |
| SF100 4w | 0.383 / 0.391 | 66.7 | 0.312 / 0.324 | 58.1 | 0.455 / 0.401 | 0.325 | 0.440 / 0.357 |
| SF100 8w | 0.309 / 0.312 | 49.3 | 0.229 / 0.236 | 39.7 | 0.324 / – | – | – |
| SF100 16w | 0.265 / 0.272 | 41.8 | 0.187 / 0.193 | 31.1 | 0.299 / – | – | – |

(The fix1 and main columns are geomeans over 94.) NVMe-cold at 8 and 16 workers has no earlier counterpart; it is new with this record.

**Where the bytes came from** (sum over the timed pass):

| | worker S3 GETs (GB) | coordinator S3 GETs (GB) |
|---|--:|--:|
| S3-cold SF1000 4w / 8w / 16w | 110.6k (201.7) / 115.6k (203.8) / 133.2k (208.0) | 4.4k (0.41) / 4.4k (0.42) / 4.5k (0.43) |
| S3-cold SF100 4w / 8w / 16w | 22.2k (24.8) / 29.6k (27.9) / 43.3k (34.6) | 621 (0.06) each |
| NVMe-cold, every rung | **0** | 69 (<1 MB; Iceberg metadata re-read after the restart) |
| Warm SF1000, every rung | 0 | 0 |
| Warm SF100 4w / 8w / 16w | 66 / 162 / 1 (≤0.1 GB) | 0 |
| Fuzz SF1000 / SF100 | 12–14k (21 GB) / 3–5k (3–4 GB): partitions the other seeds touch for the first time | 0 |

**Reuse control (4 workers, one warm pass with `reuse.enabled=false`):** SF1000 1.826 / 1.948, suite 457.6 s (warm with reuse: 1.842, 457.9 s), so join-build reuse has no effect there. SF100 0.260 / 0.274, suite 52.1 s (with reuse 0.253, 51.1 s): reuse is worth 3% at SF100, as in the cold-fairness record (4%).

**Against ClickHouse at matched price (4 workers; ClickHouse numbers are the published ones, not rerun):** warm SF1000 1.842 against ClickHouse MergeTree 2.172 (Lakeserve 1.18× faster), SF100 0.253 against 0.321 (1.27×). Cold over local disk: SF1000 1.895 against 2.240 (1.18×), SF100 0.312 against 0.331 (1.06×).

## What changed per statement (warm, qual seed, seconds)

| SF1000 | cand 4w | cand 8w | cand 16w | fix1 4w | fix1 8w | fix1 16w | main 4w |
|---|--:|--:|--:|--:|--:|--:|--:|
| q75 | 8.66 | 4.92 | 2.37 | 56.84 | 55.23 | 57.51 | 59.30 |
| q05 | 2.10 | 1.15 | 0.61 | 18.79 | 19.42 | 19.40 | 21.34 |
| q78 | 14.87 | 7.12 | 3.50 | 140.10 | 39.61 | 11.87 | 144.21 |
| q39a | 0.56 | 0.56 | 0.46 | 2.40 | 2.34 | 2.23 | 2.56 |
| q39b | 0.45 | 0.42 | 0.42 | 2.25 | 2.23 | 2.19 | 2.46 |
| q28 | 6.76 | 3.24 | 1.92 | 7.19 | 3.41 | 1.75 | 115.13 |
| q88 | 7.02 | 3.68 | 2.19 | 7.27 | 3.82 | 2.05 | 90.75 |

| SF100 | cand 4w | cand 8w | cand 16w | fix1 4w | fix1 8w | fix1 16w | main 4w |
|---|--:|--:|--:|--:|--:|--:|--:|
| q75 | 0.79 | 0.51 | 0.43 | 3.32 | 3.16 | 3.10 | 3.42 |
| q05 | 0.31 | 0.27 | 0.25 | 1.42 | 1.34 | 1.32 | 1.46 |
| q78 | 1.19 | 0.66 | 0.44 | 2.45 | 1.09 | 0.51 | 2.49 |
| q39a | 0.27 | 0.30 | 0.32 | 0.93 | 0.97 | 0.97 | 0.95 |
| q39b | 0.25 | 0.27 | 0.28 | 0.94 | 0.93 | 0.94 | 0.93 |

q75 and q05 now scale with workers (they were flat at every size on fix1). q78 at 4 workers falls from 140 s to 14.9 s. q28/q88 (the #367 targets) are unchanged from fix1, which is expected: they are 13–16× faster than main.

**Statements more than 10% and 0.1 s faster than published fix1 (warm):** SF1000 4w: 15 (q05 q06 q24a q27 q39a q39b q69 q75 q76 q77 q78 q79 q80 q82 q85); 8w: 10; 16w: 12. SF100 4w: 10; 8w: 8; 16w: 4. The full list per rung is in the per-statement CSV.

**Statements that looked slower, and the alternating repeats.** Every statement more than 10% and 0.1 s slower in warm than published fix1 (or than the 2026-11-28 fix1 sample, at 4 workers) was rerun on the same cluster, alternating binaries: cand, fix1, cand, fix1, 4 passes per round, pass 0 dropped, median of 6, with a control statement (q48 or q42).

| Rung | Flag (ladder, fix1 → cand) | Repeat median, cand / fix1 | Verdict |
|---|---|---|---|
| SF1000 4w | q57 3.96 → 4.44 s | qual 4.24 / 4.28 (0.99), 23: 3.18 / 3.15 (1.01); control q48 ratio 1.02 (qual) and 1.00 (23) | noise |
| SF100 4w | q50 0.21 → 0.31 s | qual 0.237 / 0.238 (1.00), 11: 0.242 / 0.232 (1.04) | noise |
| SF100 4w | q72 0.82 → 0.94 s | qual 1.05 / 1.06 (0.99), 11: 1.06 / 1.08 (0.98) | noise |
| SF100 4w | q64 0.77 → 0.90 s (against the 2026-11-28 sample) | qual 0.80 / 0.84 (0.95), 11: 0.84 / 0.90 (0.94) | noise; control q42 ratio 1.04 (qual) and 1.01 (11) |
| SF1000 8w | q76 1.45 → 1.64, q89 1.02 → 1.16, q92 0.36 → 0.47, q98 1.02 → 1.18 s | q76 0.81 / 0.80, q89 0.78 / 0.80, q92 0.20 / 0.21, q98 0.73 / 0.73 (qual; seed 23 the same within 1%); control q48 ratio 1.01 (qual) and 1.00 (23) | noise (rerun on 8 workers after shrinking from 16) |
| SF1000 16w | q24b 1.53 → 1.72, q25 0.78 → 1.01, q67 11.84 → 13.69 s | q24b 1.48 / 1.61 (0.92), q25 1.03 / 1.05 (0.98), q67 12.75 / 12.58 (1.01); seed 11 the same or faster; control q48 0.81 / 1.13 (0.72) | noise |

No statement is slower than fix1 by more than 10% after repeats, at any rung.

## Many users (conc.py BI mix, 60 s warm-up + 300 s measured per level, one sample each)

| SF100 | users | QPH candidate | QPH fix1 (published) | p50 / p95 / p99 (s) | peak node memory |
|---|--:|--:|--:|---|--:|
| 16w | 1 | 27,120 | 27,792 | 0.09 / 0.29 / 0.34 | 2.5 GB |
| | 16 | 73,560 | 72,084 | 0.74 / 1.24 / 1.55 | 4.0 GB |
| | 32 | 77,820 | 76,200 | 1.38 / 2.22 / 2.62 | 7.7 GB |
| | 64 | 77,556 | 74,724 | 2.65 / 4.17 / 4.89 | 13.3 GB |
| 4w | 1 | 13,020 | 12,972 | 0.22 / 0.45 / 0.75 | 8.4 GB |
| | 16 | 24,240 | 23,760 | 2.07 / 4.74 / 7.31 | 7.3 GB |
| | 32 | 24,636 | 23,664 | 4.12 / 9.68 / 13.56 | 9.3 GB |
| | 64 | 23,904 | 23,568 | 8.78 / 17.91 / 23.56 | 12.2 GB |

| SF1000 | users | QPH candidate | QPH fix1 (published) | p50 / p95 / p99 (s) | peak node memory |
|---|--:|--:|--:|---|--:|
| 16w | 1 | 6,180 | 6,312 | 0.50 / 0.89 / 1.74 | 13.5 GB |
| | 16 | 10,368 | 10,824 | 5.23 / 9.78 / 16.62 | 17.4 GB |
| | 32 | 10,320 | 10,884 | 11.02 / 19.42 / 24.84 | 18.8 GB |
| 4w | 1 | 2,100 | 2,088 | 1.52 / 2.91 / 4.40 | 20.6 GB |
| | 16 | 2,736 | 2,532 | 14.28 / 34.03 / 148.36 | 24.4 GB |
| | 32 | 2,712 | 2,688 | 34.44 / 76.96 / 158.45 | 40.6 GB |

The BI mix contains no union or ordered-aggregate statements, so the candidate should match fix1 here, and it does within ±8% (one 300 s sample per level). SF1000 at 16 workers is 4–5% lower than published; that was not repeated. Peak memory is the largest allocated value on any node (the published table split coordinator and worker). No errors, no admission queueing, no memory cancellations, and every answer matched its single-user digest or the published BI digests.

## Correctness

- **Errors and timeouts:** none, in any pass of any rung, BI level or repeat.
- **Against the DuckDB 2.0.1 oracle** (compare.py rule: equal to the NULLS LAST or NULLS FIRST answer, exactly or within 1e-4), first answer of every statement in every protocol at every worker count:
  - SF100: 101/103 qual and 406/412 fuzzed match, at 4, 8 and 16 workers and in every protocol. q49 and q54 differ (known SQL-semantics cases, on every seed).
  - SF1000: 99/103 qual and 197/206 fuzzed match, everywhere. q49 and q54 as above; q65 (all ties under LIMIT) and seed 23 q18 (ties inside groups) are the known tie cases.
  - **q23b at SF1000 is wrong on every rung, seed and protocol: the known #364 regression, not caused by this build.** Rows returned (correct: qual 100, seed 11 100, seed 23 97): 4w qual 100 (wrong set) / 9 / 10; 8w 100 (wrong set) / 1 / 4; 16w 88 / 1 / 1. Its times are in the geomeans (29.5 s at 4w, 9.4 s at 16w) but do not measure a correct answer.
- **Stability:** within each rung, every statement returned the same digest in every protocol, except SF1000 q65, the tie case.
- **Nothing new is wrong.** The oracle mismatch set is identical to the one published for fix1 and main.

## Caveats

- Cold and fuzz numbers are single passes; warm is the median of 3 (SF100) or 2 (SF1000). The published fix1 S3-cold at SF100 (0.455) looks like a slow sample (the cold-fairness rerun of the same binary gave 0.401–0.405), so the candidate's S3-cold gain at SF100 4w is about 5% against the second sample, not 16%.
- The candidate ran on different Spot hosts and on a different day from fix1. The repeats compared the two binaries on the same hosts; the ladder comparisons did not.
- The 8-worker flags were repeated on 8 workers after the cluster shrank back from 16. The 8 remaining workers are the same hosts as in the 8-worker ladder.
- BI ran right after the SF100 rung at 4 workers and right after the SF100 rung at 16 workers, with the processes warm; the published 4-worker BI ran after a restart.
- Spot: no evictions (worker count unchanged before and after every rung, BI run and repeat round).
- Mistake: the first grow to 8 workers launched two m8gd.8xlarge on-demand instances (i-015b936391ff01076, i-04af57976067933d1) because the driver did not pass the worker type. The guard stopped the run before any measurement; they were terminated after 13 minutes and the grow was redone with m8gd.4xlarge Spot.
- The on-demand vCPU quota (300) was nearly full with other streams' instances; all workers in the record are m8gd.4xlarge Spot.

## Spend (list price, on-demand rates)

| Item | Hours | Cost |
|---|--:|--:|
| Workers m8gd.4xlarge ($0.92256/h): 1–4 4.6 h each, 5–8 2.2 h each, 9–16 1.45 h each | 38.9 | $35.9 |
| Coordinator m8gd.xlarge ($0.23064/h) | 4.6 | $1.1 |
| Client m8gd.xlarge | 4.7 | $1.1 |
| Mistaken 2 × m8gd.8xlarge ($1.84512/h) | 0.44 | $0.8 |
| Dev box m8gd.8xlarge ($1.84512/h), started by this stream 07:48, stopped 12:31; shared with the snowflake stream's build at 08:00–08:10 and otherwise idle | 4.7 | $8.7 |
| S3 requests (about 1M GETs) | | $0.4 |
| **Total** | | **about $48** of the $75 stream budget |

## Files

- Per statement and per run: [results/statements/2026-11-29-tpcds-candidate-ladder.csv](../results/statements/2026-11-29-tpcds-candidate-ladder.csv) (raw records: `2026-11-29-tpcds-candidate-ladder.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv)) (every ladder, repeat and sanity record, field `run` names scale, workers and protocol) and [results/reports/2026-11-29-tpcds-candidate-ladder-perq.csv](../results/reports/2026-11-29-tpcds-candidate-ladder-perq.csv) (candidate warm/cold per statement beside published fix1 and the 2026-11-28 fix1/main).
- BI: [results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv](../results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv) (raw records: `2026-11-29-tpcds-candidate-bi-conc.jsonl.gz` in the raw-data release, [raw/MANIFEST.csv](../raw/MANIFEST.csv)) (every query and 2 s memory sample).
- Full answers, plans, S3/block-cache counters and client logs: `s3://lakeserve-bench-289473115160-usw2/tmp/embb113-lakeserve/lakeserve-results.tgz`; scripts (rung.sh, drive*.sh, analyze.py, oracle_check.py, repan.py, conc.py, tpcds_bench.py): `…/tmp/embb113-lakeserve/scripts.tgz`.
