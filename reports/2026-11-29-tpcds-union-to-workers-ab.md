# TPC-DS SF100 + SF1000: union branches exchanged on the workers (capy/union-to-workers) vs #367 head

Thread EMBB-113 (stream "union"), 2026-11-28 to 2026-11-29. Follows [the cold-fairness audit](2026-11-28-tpcds-cold-fairness-nvme-cold.md) and [the fix1 A/B](2026-11-26-tpcds-sf100-fix1-coordinator-builds-ab.md). The design note is [2026-11-29-tpcds-union-to-workers-design.md](2026-11-29-tpcds-union-to-workers-design.md).

## Question

Can the union work in TPC-DS q75 and q05 (today joined, unioned and aggregated on the 4-core coordinator) move onto the workers through one general planner rule, with no answer changed and no statement regressing in the TPC-DS ladders at 4 and 16 workers, the sf1 suite or a 16-user concurrency mix?

## Builds

| Name | Lakeserve (contrastdata/lakeserve) | DataFusion / arrow-rs forks | Profile | sha256 of binary |
|---|---|---|---|---|
| base | 2bb9d68d (lakeserve#367 head = main e93bfb87 + #367) | as pinned by 2bb9d68d | fast-release, aarch64 | e5304b7ad3b208d4d85389137a2e3662a4e6fd3354bb5483c05986ed15203a86 |
| change | 5f8d6660 (branch capy/union-to-workers, one commit on 2bb9d68d) | same | fast-release, aarch64 | f4ed5b88e2c20aec447313148bc9208868954111aa2beb348beba0b7156a1dd0 |

The change adds a planner rule (ExchangeUnionBranches) that pushes a hash exchange below a union, one per branch, and an operator (PartitionedUnionExec) that unions the branch exchanges partition by partition. It applies only when the existing placement leaves the coordinator computing over more gathered bytes than one exchange's price (128 MiB) and the rewrite lowers that. No query names or plan shapes are hard-coded. Binaries were built on the dev box and published to s3://lakeserve-bench-289473115160-usw2/tmp/embb113-union/bin/{base,change}/. Before every rung and every repeat round, every node was checked on the expected sha.

## Hardware and setup

- Cluster embb113-union, us-west-2: coordinator m8gd.xlarge on-demand. Workers were m8gd.4xlarge spot: 4 workers first, then grown to 16 workers (all spot) for the 16-worker rungs. The worker count was checked before and after every rung, there were no evictions, and both builds ran on the same nodes.
- Client m8gd.xlarge on-demand in the same subnet, connected over Spark Connect. Data: Iceberg tables in Glue lakeserve_tpcds_bench_sf100 and lakeserve_tpcds_bench_sf1000 (s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg). The sf1 suite read glue.lakeserve_sfbench.
- Prices used for cost (us-west-2 on-demand list, even for spot): m8gd.4xlarge $0.92256/h, m8gd.xlarge $0.23064/h, dev box m8gd.8xlarge $1.84512/h.
- Caching: lakeserve.reuse.rows = false (LAKESERVE_REUSE=off), so no complete-result reuse. Block cache and join-build reuse were on, as in the earlier ladders. No other load ran on the cluster.

## Protocol

1. **Ladder** (ladder.sh), on the same cluster with alternating build order: cold is one pass of the qualification seed after a restart of every node with block cache and page cache dropped. Warm is the min of 3 passes at SF100 and the min of 2 at SF1000. Fuzz is one pass each of dsqgen seeds 11/23/37/59 at SF100 and 11/23 at SF1000. Order: 4 workers base then change; 16 workers SF100 change then base, SF1000 base then change.
2. **Repeat** of every statement that the ladder showed more than 10% and 0.25 s slower on the change (single samples). These ran in two interleaved rounds (base, change, base, change), 4 passes per build per round with pass 0 discarded, reported as the median of 6. One further repeat ran 3 rounds (median of 15).
3. **CPU** of q75 and q05 per node, in CPU-seconds from /proc, on each build.
4. **EXPLAIN** of all 103 qualification statements on both builds at each scale and worker count, compared after dropping query ids.
5. **Concurrency**: 16 users at SF100 on 4 workers running a fuzzed statement mix, 60 s warm-up plus 300 s measured, in the order base r1, change r1, base r2, change r2.
6. **sf1 suite** (benchmarks/snowflake-iceberg bench.py, --runs 5, std and heavy suites, warm and fuzz) on 4 workers, with an alternating rerun of h04/h08.

## Results

### Ladder geomeans (change / base)

| Rung | cold | warm | fuzz | cold sum base → change | warm sum | fuzz sum |
|---|---|---|---|---|---|---|
| SF100, 4 workers | 0.992 | 0.995 | 0.966 | 75.9 → 72.7 s | 49.8 → 46.7 s | 245.1 → 229.5 s |
| SF1000, 4 workers | 0.961 | 0.972 | 0.960 | 665.7 → 599.3 s | 643.2 → 582.9 s | 1348.4 → 1214.5 s |
| SF100, 16 workers | 0.980 | 0.961 | 0.963 | 43.4 → 40.4 s | 28.7 → 24.9 s | 131.4 → 115.8 s |
| SF1000, 16 workers | 0.937 | 0.897 | 0.889 | 242.4 → 173.5 s | 234.1 → 154.2 s | 493.9 → 323.6 s |

No statement or run returned an error or timed out on either build.

### Target statements (qualification seed)

| Query | SF | workers | cold base → change | warm base → change |
|---|---|---|---|---|
| q75 | 100 | 4 | 3.55 → 0.82 s | 3.25 → 0.72 s |
| q05 | 100 | 4 | 2.74 → 1.52 s | 1.46 → 0.30 s |
| q75 | 100 | 16 | 3.23 → 0.43 s | 3.17 → 0.42 s |
| q05 | 100 | 16 | 2.67 → 1.34 s | 1.39 → 0.25 s |
| q75 | 1000 | 4 | 55.4 → 8.74 s | 51.2 → 8.61 s |
| q05 | 1000 | 4 | 19.9 → 4.28 s | 18.3 → 2.12 s |
| q75 | 1000 | 16 | 51.5 → 2.54 s | 61.3 → 2.43 s |
| q05 | 1000 | 16 | 21.2 → 2.12 s | 19.1 → 0.62 s |

On base, q75 and q05 do not scale with workers: q75 SF1000 warm is 51 s at 4 workers and 61 s at 16. On the change, q75 drops from 8.6 s at 4 workers to 2.4 s at 16. Fuzzed seeds show the same pattern; see the raw CSV.

### CPU (CPU-seconds, one run, wall-clock seconds)

| Query | Build | SF | workers | Wall | Coordinator | Workers (range) |
|---|---|---|---|---|---|---|
| q75 | base | 100 | 4 | 3.5 s | 13.3 | 7.9–11.0 |
| q75 | change | 100 | 4 | 1.0 s | 0.2 | 11.8–14.5 |
| q05 | base | 100 | 4 | 1.5 s | 6.3 | 2.1–3.0 |
| q05 | change | 100 | 4 | 0.3 s | 0.1 | 1.6–4.1 |
| q75 | base | 1000 | 4 | 49.5 s | 183.1 | 70.9–78.5 |
| q75 | change | 1000 | 4 | 7.3 s | 1.0 | 102.9–111.8 |
| q05 | base | 1000 | 4 | 15.6 s | 60.4 | 18.0–21.3 |
| q05 | change | 1000 | 4 | 1.3 s | 0.3 | 17.3–17.9 |
| q75 | base | 100 | 16 | 3.3 s | 13.9 | 1.8–3.8 |
| q75 | change | 100 | 16 | 0.5 s | 0.3 | 3.2–4.7 |
| q05 | base | 100 | 16 | 1.4 s | 5.5 | 0.6–1.4 |
| q05 | change | 100 | 16 | 0.3 s | 0.1 | 0.5–2.7 |
| q75 | base | 1000 | 16 | 52.7 s | 189.9 | 20.1–26.1 |
| q75 | change | 1000 | 16 | 2.7 s | 0.5 | 28.9–36.1 |
| q05 | base | 1000 | 16 | 15.8 s | 59.1 | 5.7–7.2 |
| q05 | change | 1000 | 16 | 0.7 s | 0.3 | 6.0–7.6 |

The coordinator's CPU falls from 183–190 CPU-seconds to 0.5–1.0 for q75 at SF1000. Total CPU rises by about 30% on q75: the coordinator used to receive joined rows and aggregate them once, while each branch now aggregates partially and ships partial states. That trade is the point of the change, because it spreads the work over the workers.

### Plans

Plans change only where the rule fires. All other plans are identical once query ids are dropped.
- SF100, 2 workers: q05, q75 and q77 change.
- SF100, 16 workers: q05, q75 and q77 change.
- SF1000, 4 workers: q05, q75 and q80 change.
- SF1000, 16 workers: q05, q75 and q80 change.

Each changed plan goes from partial placement to full placement ("fan_out(N), full"). q80 is under the gate at SF100 (about 40 MB of gathered rows) and over it at SF1000. q77 is rewritten at SF100 but not at SF1000, where it already places differently.

### Statements flagged by the ladder, and repeats

| Rung | Flag (ladder single sample or min) | Repeat (median, base → change) | Verdict |
|---|---|---|---|
| SF1000 4w | cold q44 1.81 → 2.57 s | qual 1.40 → 1.34 s, 23 1.49 → 1.39 s (median of 6) | noise |
| SF1000 4w | warm q13 2.65 → 3.03 s | first repeat 2.88 → 3.57 / 2.90 → 3.46 s (change bimodal); second repeat (median of 15) 2.69 → 2.67 s and 2.69 → 2.67 s, q48 control 1.96 → 1.96 s | noise (plan identical) |
| SF1000 4w | warm q24b 3.72 → 4.11 s, fuzz 23 q24b 3.41 → 3.84 s | qual 2.79 → 2.44 s, 23 2.94 → 2.26 s | noise |
| SF1000 4w | warm q61 2.91 → 3.24 s, fuzz 23 q61 2.77 → 3.13 s | first repeat qual 2.54 → 2.40, 23 2.42 → 2.67 s; second repeat (median of 15) qual 3.02 → 3.07, 23 2.86 → 3.13 s (base range 2.64–3.72 s) | noise: plan identical between builds, wide spread on base |
| SF100 16w | cold q77 0.40 → 0.73 s | qual 0.132 → 0.142 s (1.08x), 11 0.133 → 0.145 s (1.09x) | **real, about 10 ms** (see below) |
| SF1000 16w | cold q11 3.66 → 4.13 s | qual 3.47 → 3.26 s, 11 3.44 → 3.29 s | noise |
| SF1000 16w | fuzz 11 q24b 1.01 → 1.38 s | qual 1.47 → 1.49 s, 11 1.07 → 1.06 s | noise |
| SF1000 16w | fuzz 11 q34 0.95 → 1.23 s | qual 0.86 → 0.85 s, 11 0.86 → 0.86 s | noise |

The SF100 16-worker repeat also had q80 as a control (0.170 → 0.167 s) and q75 (3.26 → 0.41 s). The SF1000 16-worker repeat had q48 as a control (1.17 → 1.17 s, 0.66 → 0.68 s).

**q77 at SF100 on 16 workers** is the one consistent slowdown: 8–9% (about 10–20 ms). Warm min 0.120 → 0.141 s, fuzz 0.13 → 0.15–0.19 s, cold single sample 0.40 → 0.73 s. On 4 workers the same rewrite is faster (warm 0.193 → 0.210, fuzz 0.27–0.33 → 0.21–0.26 s, cold 0.80 → 0.55 s). q77's union reads about 408 MB of gathered rows at SF100, about 3x the 128 MiB exchange price. That price was measured on 4 workers, and an extra stage boundary costs more on 16 workers. It is well under the 0.25 s floor of the regression bar. The principled fix, if it matters, is to scale the exchange price with the worker count in the join-distribution cost model, which is shared with the join rules. It was not changed here, to avoid tuning to this benchmark.

### Concurrency, 16 users, SF100, 4 workers

| Run | Completed (300 s) | Statements/h | p50 | p95 | p99 | max | errors | answer mismatches | peak node memory |
|---|---|---|---|---|---|---|---|---|---|
| base r1 | 1960 | 23,520 | 2.10 s | 5.04 s | 7.49 s | 9.9 s | 0 | 0 | 6.9 GB |
| change r1 | 1992 | 23,904 | 2.10 s | 4.80 s | 7.11 s | 12.5 s | 0 | 0 | 7.1 GB |
| base r2 | 1967 | 23,604 | 2.16 s | 4.90 s | 7.74 s | 10.3 s | 0 | 0 | 7.9 GB |
| change r2 | 1966 | 23,592 | 2.16 s | 5.12 s | 7.13 s | 10.2 s | 0 | 0 | 7.4 GB |

Mean throughput was 23,562 statements/h on base and 23,748 on change (+0.8%, within run-to-run spread). Answers were checked against the single-stream ladder digests of both builds. No statement queued in admission.

### sf1 suite (4 workers, 5 runs, reuse off)

Change/base: std warm 1.007, std fuzz 0.987, heavy warm 1.009, and every answer matched. Heavy fuzz first read 1.070, from h04 (10.14 → 13.15 s) and h08 (5.09 → 6.32 s). An alternating rerun gave h04 base 13.13 and 13.32 s against change 12.93 and 13.07 s, and h08 base 6.39 and 6.51 s against change 6.39 and 6.43 s. The plans of h04 and h08 are identical between builds once query ids are dropped, so this is noise.

## Correctness

- The 4-worker and 16-worker ladders give the same answers on both builds.
  - SF100: every statement digest is the same on both builds.
  - SF1000: the only difference is q65 in some passes. Its LIMIT ties order differently from pass to pass, and base's own passes vary the same way.
- Against the DuckDB oracle with Spark NULL ordering (duckdb_sp), both builds match equally:
  - SF100: 503 identical, 4 within 1e-4 and 8 differing (q49 and q54 semantics cases, known).
  - SF1000, at both 4 and 16 workers: 290 identical, 6 within 1e-4 and 13 differing of 309. The differences are q49, q54, q65 (LIMIT ties), q18 seed 23 (LIMIT ties) and q23b.
- q23b at SF1000 is a known pre-existing wrong answer (#364). It is identical on both builds and not counted as a regression.
- In the repeats, every statement returned one digest across all passes of both builds.
- Unit and integration tests: \`cargo test -p lakeserve-distributed\` (398 lib tests plus integration tests, including 12 new ones) and \`cargo test -p lakeserve\` (65 passed, 1 ignored) both pass, and \`cargo clippy -p lakeserve-distributed --all-targets\` is clean.

## Caveats

- Workers were spot instances; there were no evictions during any measured rung.
- Cold and fuzz are single samples. Every flag was repeated with the builds alternating on the same cluster, as described above.
- The 128 MiB exchange price comes from the existing cost model, measured on 4 workers. It was not tuned for this change, which is why q77 on 16 workers is slightly slower.
- Not run: an 8-worker rung, and the ClickBench and short-query scoreboard cells.
- Cost, at list prices: about $51 for the whole stream.
  - Coordinator, client and the first 4 workers: 00:09–05:56Z (5.8 h) at $4.15/h, $24.0.
  - The 12 added workers: 04:39–05:56Z (1.3 h) at $11.07/h, $14.2.
  - The dev box's share: 23:14–05:56Z (6.7 h) at $1.845/h, $12.4. The dev box stays up for other streams.

## Raw data

- Per statement: [raw/2026-11-29-tpcds-union-to-workers-ab.csv](raw/2026-11-29-tpcds-union-to-workers-ab.csv). Columns are sf, workers, phase, seed, query, base_s, change_s, statistic and digest_equal. The statistic is a single sample for cold and fuzz, and the min of 3 (SF100) or 2 (SF1000) for warm.
- All run JSONL, the repeats, the concurrency run and the EXPLAIN plans: s3://lakeserve-bench-289473115160-usw2/tmp/embb113-union/raw/union-runs.tgz (14.8 MB).
