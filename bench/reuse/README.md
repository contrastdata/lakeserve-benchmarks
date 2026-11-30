# Dashboard reuse measurements

The [deployment profile](https://github.com/contrastdata/lakeserve/blob/main/packaging/dashboard-reuse.toml) enables complete-result reuse,
caps a result at 8 MiB and allows the cache to use up to 1/16 of the server budget. In five
paired runs on an 8-vCPU EC2 c7i.2xlarge, each arm received 200 SF10 queries at seven per
second, half seeded repeats and half first-seen date ranges. Values are medians across runs.

| Mode | Server CPU per run | Repeat p95 | First-seen p95 | Cache hits | Retained |
| --- | ---: | ---: | ---: | ---: | ---: |
| Off | 178.51 s | 144.15 ms | 149.93 ms | 0 | 0 |
| Results only | 91.02 s | 9.64 ms | 150.40 ms | 100 | 0.08 MiB |
| Results, subplans and join builds | 90.32 s | 9.72 ms | 149.41 ms | 100 | 101.60 MiB |

On a separate zero-repeat workload, results-only CPU matched baseline at the median, and
first-seen p95 increased by 2% in paired comparisons. On a wide-result workload an 8 MiB
entry cap served all 30 repeats per run; a 1 MiB cap served none. A changed HAVING predicate
above a reusable aggregation reduced CPU from 1.14 s to 0.01 s with subplan reuse. Across the
twelve selected TPC-DS queries alone, the paired CPU ratio with all reuse enabled ranged from
0.99 to 1.03. The results support enabling subplan reuse separately when expensive
intermediate results recur.

The governor can release cached results under pressure, but queries still need memory to
merge spilled sort runs. On a modeled 768 MiB node with eight clients, all configurations
including reuse-off reached the 65-second deadline in both rounds. With two clients at normal
parallelism, results-only had four recorded query errors and one trial timeout in three runs.
At two execution partitions it completed all 108 queries over three runs. These figures
describe the measured binary and workload. They do not establish a minimum node size.

The [study archive](2026-11-23.tar.gz) contains the per-request measurements, SQL, response
digests, run-level tables, harness, and benchmark-only spill instrumentation. Extract it and
start with `reuse-study/reproduce.md`. It records the historical rollout recommendation for
Lakeserve `02196a5` and DataFusion `65fa603d36`. For current defaults see the
[deployment guide](https://github.com/contrastdata/lakeserve/blob/main/packaging/DEPLOY.md#reuse-of-what-queries-compute).

## Adaptive join builds

These SF10 runs compare the shipped settings with adaptive join-build reuse. Each changing-probe
trace starts with empty engine caches and includes the first build and admission costs. Graviton
used six paired blocks on an m8gd.8xlarge at Lakeserve `5fdc174`. Intel used five on an
m7i.2xlarge at `1a58ce8`, before the cache-aware worker routing change. Both Graviton builds
include the same fix for stack use during catalog lookahead. Percentages are medians of paired
elapsed-time changes. A positive value means longer execution.

| Workload | Graviton | Intel |
| --- | ---: | ---: |
| Five recurring customer builds, eight passes | −10.5% | −6.9% |
| Recurring and one-use customer builds, eight passes | −4.0% | −3.2% |
| Five recurring supplier builds, eight passes | −1.6% | — |
| All builds used once | +1.0% | −0.5% |
| All builds used twice | +1.1% | — |
| TPC-H, first pass, fully cold | +3.0% | +0.6% |
| TPC-H, next two warm passes | −0.3% | −0.1% |

Recurring customer and mixed traces improved in every pair on both machines. The customer trace
retained 88 MiB at the default 409.6 MiB budget. At a 64 MiB budget, adaptive packing retained
55 MiB, served 25 changed-probe joins that eager admission missed, and cut elapsed time by 9.8%
against eager admission in the same binary. Three counter runs at that budget recorded 3.9%
fewer instructions than main. The one-use and twice-only traces retained no join tables.

Across three two-worker pairs, partitioned execution of the customer trace took 2.7% less time.
With the single-worker scan threshold raised to exercise cache-aware routing, the recurring trace
took 4.9% less time in five pairs. The worker holding the build served ten hits per trial.
The first-use routing control changed by −0.3% and recorded zero worker hits.

The first Graviton installation took 2.63 s on main and 2.71 s on the candidate for all 22
cold TPC-H queries. About 44 ms of the difference was in Q1, which has no join. In 12 additional
cold blocks with hardware counters, elapsed time changed by +0.9% against main and by 0.0%
when toggling adaptive reuse in the same binary. Across nine fresh executable installations,
the paired change against main was −0.1%. Prefaulting the executable while keeping the data
cold gave −0.5% across six blocks. The benchmark-mode control recorded no cross-query reuse
on either binary.

Warm stock TPC-H varied as the memory governor evicted cached entries. At shipped settings,
four eight-pass Graviton pairs ranged from 31% faster to 72% slower, with a median of 14%
faster. With complete-result reuse disabled, the three-pass suite took 2.0% longer and the
cache held 278 MiB at the median. The eight-pass change was +2.4%. Six additional eight-pass
blocks toggled only join reuse within the same executable, with complete-result reuse still
disabled. Adaptive execution took 2.5% less time at the median, with individual pairs from
10.8% faster to 14.6% slower. On the mixed changing-probe trace, the same toggle saved 4.6%
and all six pairs improved.

A final Graviton comparison used Lakeserve `dc841f6` and DataFusion `17d5a3c`. These
include the merged stack fix, stable Spark decimal result fingerprints, capped join Bloom
filters and updated sort memory limits. Across four pairs, recurring customer joins took
10.1% less time, mixed traffic took 4.0% less and one-use joins took 0.9% longer. With a
prefaulted executable and cold data, the full 22-query TPC-H pass changed from 2.569 s to
2.558 s (−0.8% paired). The next two warm passes changed from 0.816 s to 0.817 s (+0.5%
paired). The three-pass total changed by −0.5%.

The study verified 20,618 timed SQL responses against the other configurations, including
every TPC-H answer against an independent SF10 archive. All 3,400 scheduled dashboard
responses matched across releases. Median server CPU changed by
−0.3% on the mixed dashboard and +0.1% on the 2 GiB pressure run. Paired p95 latency changed by
+0.4% and +1.7%, respectively. The [qualification archive](2026-11-24.tar.gz) includes query
digests, timings, worker counters, hardware profiles, exact source patches and reproduction
instructions.
