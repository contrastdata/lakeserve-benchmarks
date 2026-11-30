# LakeServe worker routing measurements

Two changes were benchmarked independently. The manifest comparison changes the ownership of streaming Iceberg work. The worker-selection comparison uses that manifest revision as its baseline and changes single-worker placement and shared-load reporting. The [study archive](2026-11-24.tar.gz) contains the SQL, raw trials, fixture generators, placement microbenchmark and reproduction instructions. All byte figures come from LakeServe's object-store counters, and all SQL results were verified.

File-range affinity and shared-worker load reporting apply with the default settings. To use resident hash tables for placement, enable `SET lakeserve.reuse.join_builds=true` in the session. This was the default on the measured revisions. Current LakeServe defaults to bounded whole-result reuse and makes join builds opt-in.

| Workload | Baseline | Change |
| --- | ---: | ---: |
| Prune one of 48 equal manifests, surviving bytes reassigned over 60 layouts | 100% | 2.94% |
| Change a warm filter from 47 to 42 partitions, total GET bytes | 1,938,410 | 374,794 |
| Same filter, median SQL on direct MinIO / with 5 ms added per request | 18.05 / 78.28 ms | 15.15 / 57.73 ms |
| Add a third worker, next query GET bytes | 3,248,807 | 1,685,157 |
| Cold Spark Connect first nonempty batch, median over 40 pairs | 43.76 ms | 43.69 ms |
| Change a warm Spark Connect filter, first nonempty batch | 17.73 ms | 15.40 ms |
| Eight-file subsets after warming individual files, mean worker GET bytes | 434,168 | 355,247 |
| Resident hash table hits across four single-worker probe cohorts | 154 / 176 | 176 / 176 |
| Shared-worker foreground p50 / p95, 352 requests per arm | 104.49 / 175.48 ms | 3.40 / 30.72 ms |
| Same query idle, p50 / p95 | 3.50 / 3.97 ms | 3.23 / 3.98 ms |

The manifest placement microbenchmark took 17.0 → 21.7 ms at 100,000 manifests and 64 workers (0.001 → 0.008 ms at 48 manifests and two workers). Tight byte budgets preserved cold work balance and limited movement when filtered manifests disappeared. On four workers with 1, 2, 4, and 8 cores and 240 unequal files, removing one moved 21.06% → 0.98% of surviving bytes. Adding a fifth worker moved 67.04% → 24.13%.

For the large join where one placement avoids rebuilding the table, mean worker reads fell from 3.12 MB to 1.91 MB per probe. On the initial physical layout p50 rose from 138.31 to 145.95 ms while p95 fell from 169.55 to 159.58 ms. With MinIO pinned separately, interchanging the workers' physical CPU sets reversed the sign of the median latency difference. Across 26 equally represented pairs the median was 148.05 → 145.48 ms, p95 180.69 → 165.18 ms, and hits 78/104 → 104/104. The other build location, which was warm in both versions, had p50 146.23 → 145.72 ms and p95 161.84 → 165.76 ms. The scheduler uses cache value and live work to choose a worker. Actual probe latency also depends on that worker's compute throughput.

The eager single-task control had identical GET bytes throughout. In 40 direct-MinIO pairs the cold median was 125.90 → 130.87 ms (paired difference +5.93 ms, 95% bootstrap interval −3.13 to +13.46). In a further 19 pairs with MinIO on separate cores the cold median was 140.30 → 137.80 ms. The first eager predicate change had an unchanged median in that control (41.47 → 41.34 ms) and a higher observed p95 (62.47 → 122.74 ms). Four of 59 candidate requests and one of 59 base requests exceeded 75 ms for this predicate across the unpinned and isolated tests. The 15-pair cold A/A control also had variable tails, with p95 of 266.55 and 188.14 ms for two names of the identical baseline executable.

With an additional 5 ms per object-store request, nine pairs put the eight-file subsets at 46.27 → 33.44 ms p95. The small warm join with a baseline miss went from 109.37 to 81.49 ms at p95. The large join on the initial CPU layout was 174.88 → 182.36 ms at p50 and 231.27 → 198.77 ms at p95. Every probe returned the expected join count.

## Shared-worker bursts

With a fresh report from a shared worker a coordinator could fill all of the worker's cores, so
coordinators that received a burst at once each did, on the same cache-affine worker. Each now
claims, per report, the larger of its reserved share of the cores and its share of the idle cores
the report shows. The [burst archive](2026-11-24-bursts.tar.xz) holds the harness, raw trials and
procedure. The measurements below were taken on one 8-vCPU host with workers of two or three
cores, five alternating fresh-cluster pairs per workload, and verified every result.

| Workload, p50 / p95 / p99 ms | Baseline | Change | Peak queries on a worker |
| --- | ---: | ---: | ---: |
| 2 coordinators burst onto 3 workers of 2 cores | 56.0 / 88.8 / 120.1 | 41.4 / 71.3 / 86.2 | 4 → 3 |
| 4 coordinators, 3 workers of 2 cores | 75.5 / 142.9 / 172.6 | 70.7 / 108.6 / 138.4 | 8 → 5 |
| 2 coordinators, 2 workers of 3 cores | 65.1 / 106.2 / 121.0 | 53.3 / 91.3 / 111.9 | 6 → 5 |
| One of 2 coordinators bursts, 3 workers | 41.2 / 70.5 / 82.8 | 39.4 / 63.6 / 76.8 | 2 → 1 |
| Shared-worker foreground under load (#263) | 5.7 / 8.3 / 17.8 | 5.2 / 7.0 / 15.8 | |
| Resident-build probes (#263), hits | 235.4 / 268.2, 20/20 | 226.1 / 265.3, 20/20 | |

A lone coordinator now spills a burst beyond its claim to the next worker, which reads the file
cold: worker GET bytes rose from 3.2 to 6.1 MB per trial. With 5 ms added per object-store request
its p95 / p99 went from 83.8 / 96.7 to 85.0 / 102.6 ms, while the 2×3 burst went from
66.8 / 111.7 / 132.9 to 46.2 / 93.9 / 111.4 ms. The bounded-load share rule can still place about
one query per coordinator beyond a worker's cores, as it rounds each coordinator's share up.
