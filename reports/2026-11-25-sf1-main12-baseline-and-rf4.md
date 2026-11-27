# sf1: main12 baseline, and the h01 runtime filter fix (rf4) against it

Thread EMBB-104, 2026-11-25.

## Question

1. Does the newest main (main12, which adds #353 shared subplans and #355 runtime filter key tracing) change the sf1 suites against main11?
2. Does the runtime filter capacity fix (branch `capy/runtime-filter-capacity`, build rf4) hold up against main12, the baseline it was merged with? The earlier record `2026-11-25-sf1-runtime-filter-capacity-rf4.md` compared it with main11 only.

## Builds

All builds are `fast-release` builds of the lakeserve binary, made on the EC2 dev box, with DataFusion fork 1ef2343061bde99c3b66f6422ad0bebbc1250874 and arrow-rs fork 7d1954ae4e063c12ce189c8600d9df315e6a89b2.

- **main11:** contrastdata/lakeserve 666b1a0d (sha256 9a8d43aa…). Numbers from `sf1-heavy-main11-warm2`, `sf1-std-main11-warm`, `sf1-{heavy,std}-main11-fuzz`.
- **m12:** contrastdata/lakeserve origin/main 31ba6a9a (#355 on top of #353 on top of 666b1a0d). sha256 e5da20803fe4fcc96d8988d96f82ecdeb435572885eeaa2234c6bc04618f604a.
- **rf4:** 31ba6a9a merged with commit 7bbfa286 ("Apply runtime filters to large build sides") at 3fda806f, built by the h01 subagent.

## Setup

- **Cluster sfbench:** m8gd.large coordinator plus 4× m8gd.4xlarge workers, us-west-2, priced at $3.87/h.
- **Data:** Iceberg sf1 in Glue database lakeserve_sfbench, on S3 bucket lakeserve-bench-289473115160-usw2.
- **Protocol:** bench.py, Lakeserve only, 5 timed rounds per query (median of 5 shown), warm (unfuzzed) and `--fuzz`. `lakeserve.reuse.enabled = false`. Each build was installed with `cluster.sh use` and run under the cluster lock, so nothing else ran on the cluster.
- **Timing:** m12 ran 22:40–23:03 UTC. rf4 ran right after it, before 23:25 UTC.

## Correctness

Every query in every round matched the reference answers on m12 and on rf4. There were no errors and no timeouts.

## main12 vs main11 (median of 5, seconds)

```
heavy warm: main11 86.18s m12 84.58s -1.9%
  h01_  11.87  11.66  -1.7% ok
  h02_  11.28  10.88  -3.5% ok
  h03_   7.03   7.01  -0.3% ok
  h04_  15.03  14.72  -2.1% ok
  h05_   6.20   6.08  -1.9% ok
  h06_  19.90  19.75  -0.7% ok
  h07_  11.12  10.75  -3.3% ok
  h08_   3.76   3.72  -0.9% ok
heavy fuzz: main11 87.07s m12 85.69s -1.6%
  h01_  25.51  24.92  -2.3% ok
  h02_   8.26   7.91  -4.3% ok
  h03_   6.38   6.18  -3.2% ok
  h04_  11.50  11.61  +0.9% ok
  h05_   6.45   6.43  -0.2% ok
  h06_  12.37  12.25  -0.9% ok
  h07_  10.69  10.62  -0.6% ok
  h08_   5.92   5.78  -2.3% ok
std warm: main11 27.60s m12 27.22s -1.4%
  q01_   0.28   0.28  -0.5% ok
  q02_   1.76   1.69  -3.9% ok
  q03_   1.72   1.69  -2.1% ok
  q04_   3.20   3.07  -4.2% ok
  q05_   2.60   2.57  -1.1% ok
  q06_   6.02   5.99  -0.5% ok
  q07_   0.61   0.62  +2.2% ok
  q08_   3.04   2.90  -4.4% ok
  q09_   2.48   2.41  -2.6% ok
  q10_   2.44   2.43  -0.5% ok
  q11_   3.46   3.58  +3.4% ok
std fuzz: main11 26.91s m12 26.13s -2.9%
  q01_   0.46   0.45  -4.1% ok
  q02_   1.80   1.80  +0.3% ok
  q03_   2.02   1.99  -1.4% ok
  q04_   3.94   3.88  -1.4% ok
  q05_   2.52   2.49  -1.2% ok
  q06_   3.67   3.62  -1.3% ok
  q07_   0.66   0.64  -1.8% ok
  q08_   2.39   2.28  -4.9% ok
  q09_   2.44   2.37  -2.9% ok
  q10_   3.39   3.12  -7.8% ok
  q11_   3.62   3.47  -4.0% ok
```

main12 is 1.4–2.9% faster on every suite total. Most per-query moves are within the 5–10% heavy-suite noise. h01 stays at 11.7 s warm, so #353 and #355 do not fix it.

## rf4 vs main12 (median of 5, seconds)

```
heavy warm: m12 84.58s rf4 74.60s -11.8%
  h01_  11.66   7.72 -33.8% ok
  h02_  10.88   6.41 -41.1% ok
  h03_   7.01   6.99  -0.3% ok
  h04_  14.72  14.73  +0.1% ok
  h05_   6.08   6.00  -1.4% ok
  h06_  19.75  18.38  -6.9% ok
  h07_  10.75  10.71  -0.4% ok
  h08_   3.72   3.66  -1.7% ok
heavy fuzz: m12 85.69s rf4 86.57s +1.0%
  h01_  24.92  25.30  +1.5% ok
  h02_   7.91   8.05  +1.9% ok
  h03_   6.18   6.30  +2.0% ok
  h04_  11.61  11.59  -0.2% ok
  h05_   6.43   6.48  +0.8% ok
  h06_  12.25  12.21  -0.3% ok
  h07_  10.62  10.81  +1.8% ok
  h08_   5.78   5.82  +0.7% ok
std warm: m12 27.22s rf4 27.19s -0.1%
  q01_   0.28   0.28  +2.8% ok
  q02_   1.69   1.66  -1.6% ok
  q03_   1.69   1.73  +2.4% ok
  q04_   3.07   3.08  +0.4% ok
  q05_   2.57   2.53  -1.9% ok
  q06_   5.99   5.94  -0.7% ok
  q07_   0.62   0.63  +2.1% ok
  q08_   2.90   2.93  +0.9% ok
  q09_   2.41   2.42  +0.2% ok
  q10_   2.43   2.41  -0.8% ok
  q11_   3.58   3.58  +0.2% ok
std fuzz: m12 26.13s rf4 26.07s -0.2%
  q01_   0.45   0.46  +3.3% ok
  q02_   1.80   1.72  -4.5% ok
  q03_   1.99   1.97  -0.9% ok
  q04_   3.88   3.82  -1.6% ok
  q05_   2.49   2.47  -0.7% ok
  q06_   3.62   3.58  -1.2% ok
  q07_   0.64   0.63  -2.6% ok
  q08_   2.28   2.24  -1.7% ok
  q09_   2.37   2.38  +0.1% ok
  q10_   3.12   3.21  +3.0% ok
  q11_   3.47   3.59  +3.4% ok
```

- **Heavy warm:** −11.8% total. h01 goes from 11.66 to 7.72 s, below Snowflake Large's 10.63 s. h02 goes from 10.88 to 6.41 s, because its join also keeps its runtime filter now.
- **Heavy fuzzed:** +1.0% total, and every query is within ±2%. Fuzzed h01 rounds with `internet_exposed = FALSE` have about 275M build keys per owner, which is over the budget, so they run unfiltered as on main.
- **Standard, warm and fuzzed:** within ±0.2% of total. The largest per-query moves (q01 +3%, q11 fuzzed +3.4%, q02 fuzzed −4.5%) are under 0.12 s and inside run-to-run spread.

## Caveats

- Heavy-suite noise between back-to-back runs of one build is about 5–10% per query.
- rf4 was built by the subagent in its own worktree. Its source is the same as merge 3fda806f.

## Raw

`raw/2026-11-25-sf1-m12-{heavy,std}-{warm,fuzz}.json`. The rf4 results are in `$W/results/sf1-{heavy,std}-rf4-{warm,fuzz}` on Research.

## Outcome (2026-11-26)

The branch merged as contrastdata/lakeserve#359, squash commit ef015dd4, on top of main 4a561a45. Before the merge, on the branch merged with main e99cd484: `cargo +nightly fmt --all --check` passed, workspace clippy with `-D warnings` passed, and `cargo test --locked --workspace` passed with 2928 passed, 0 failed and 9 ignored.
