# TPC-DS q78 deep profile: where Lakeserve's CPU goes (EMBB-113, 2026-11-28)

## Question
At SF1000 on 4 workers q78 took 138 s with every worker at about 13.4 of 16 cores (about 1,850 CPU-s each). ClickHouse ran it in 20.6 s on one m8gd.16xlarge. The [gap report](2026-11-26-tpcds-report-lakeserve-gap-profile.md) (item 3) attributed this to per-row cost in the three sales/returns anti-join aggregations. Where exactly does the CPU go, and what would fix it?

## Answer in one paragraph
Almost none of it is per-row work. About 95% of worker CPU is spent in one operator doing avoidable work: the **partial AggregateExec of each sales branch runs in DataFusion's ordered partial aggregation stream** (`ordering_mode=PartiallySorted([0])`), because after the `d_year = 2000` filter the first group key is a constant and so counts as "sorted". That stream holds every group until its input ends (the key never changes), then drains the table in 8,192-group chunks with `EmitTo::First(8192)`. Each such emit shifts all remaining group values and rebuilds the hash table (`GroupHashTable::retain`, `MaybeNullBufferBuilder::take_n`), so draining about 7.8M groups per partition is quadratic. perf attributes 90% of worker 1's samples to that drain; EXPLAIN ANALYZE shows 7,035 of the 7,550 operator CPU-seconds as `emitting_time` of the three partial aggregates. Draining the table once (`EmitTo::All`, then slicing) cuts q78 from **140 s to 15 s** and from about **1,915 to about 205 CPU-s per worker**, with the same answer. That is below ClickHouse's 20.6 s and its CPU budget (at most about 1,300 CPU-s against Lakeserve's ~820 in total).

## Builds
- Lakeserve `contrastdata/lakeserve` origin/main **e93bfb877759d097da2a5b7d4b6f6ef04875f9f6** (fetched 23:15 UTC; lakeserve#367 not included).
- DataFusion fork `contrastdata/datafusion` branch `lakeserve` head **7473479b8c075b9ce8c0b378d31f4e580cc4ec98** (one commit, #125, ahead of e3d73306 used by the 2026-11-26 ladder). arrow-rs fork `contrastdata/arrow-rs` `lakeserve` head **7d1954ae4e063c12ce189c8600d9df315e6a89b2** (same as the ladder).
- Built on the shared dev box i-00cb7ff9a2b3d9ad4 (m8gd.8xlarge), rustc 1.99.0, `cargo build --locked -p lakeserve`:

| name | profile | flags | binary sha256 |
|---|---|---|---|
| rel-e93bfb87 | fast-release (thin LTO, 16 CGUs, stripped) | none | b0f761a4e4128da238f44c9191e201966062bbce4ce9e88f0d461a0ebb8d1fb2 |
| prof-e93bfb87 | fast-profiling (fast-release + `debug = "line-tables-only"`, not stripped) | `RUSTFLAGS="-C force-frame-pointers=yes"` | 44a7ca1471dab6eebc68ef3aadc8b2adaa993278f852449e6dfb655be52974cb |
| e2-drain-e93bfb87 | fast-release | DataFusion fork patched (experiment, below) | 1209ef000382174ca059f5ee1c070daf0b6239c39685f5fee74316b521cb504c |

Every node reported the expected sha256 (`cluster.sh use`) before each set of runs.

The E2 patch (local only, never pushed; diff in [results/reports/2026-11-28-tpcds-q78-e2-drain.diff](../results/reports/2026-11-28-tpcds-q78-e2-drain.diff)) changes one function, `OrderedPartialAggregateStream::handle_draining_final` in `datafusion/physical-plan/src/aggregates/ordered_partial_stream.rs`: after input ends it takes all partial states with the existing `take_state_batch()` (one `EmitTo::All`) and emits `batch_size` slices of that batch, instead of looping `next_output_batch()` (repeated `EmitTo::First(batch_size)`).

## Hardware, topology, price
- Own cluster `embb113-q78`: coordinator m8gd.xlarge (on-demand) and 4 workers m8gd.4xlarge (Spot, one-time), us-west-2a, Ubuntu 24.04, kernel 7.0.0-1018-aws. List price $0.92256/h per worker and $0.23064/h coordinator, so **$3.92/h**, the same shape and price as every published 4-worker number.
- Client: the dev box (same VPC/AZ), pyspark-client 4.3.0 over Spark Connect; per-node CPU from `/proc/stat` (busy = total − idle − iowait) sampled over ssh just before and after each statement.
- Worker count was 4 before and after every run; no Spot eviction happened.

## Dataset and settings
- Glue `lakeserve_tpcds_bench_sf1000` (Iceberg on s3://lakeserve-bench-289473115160-usw2/tpcds-bench/iceberg/), qualification parameters (`queries/lakeserve/qual/q78.sql`, unmodified).
- `SET lakeserve.reuse.rows = false` on every session (complete-result reuse off; join-build reuse and data caches as shipped). Warm: block cache and page cache filled by earlier runs; servers restart on each build switch, so the first run after a switch is reported but the median uses the warm runs listed.
- E1 only: `SET datafusion.execution.enable_migration_aggregate = false` (falls back to the older GroupedHashAggregateStream). Everything else default.
- Concurrency 1. The dev box was also running other subagents' builds; it is only the client, so this does not affect worker timings.

## Results: q78, SF1000, 4 workers

| build / setting | runs (s) | statistic | CPU-s per worker (each run) | coordinator CPU-s | answer |
|---|---|---|---|---|---|
| rel-e93bfb87, default | 148.8 (first after start), 139.5, 140.6 | median of the 2 warm: **140.0 s** | 1,941–1,953; 1,905–1,916; 1,911–1,918 | 8 | matches oracle |
| prof-e93bfb87, default | 139.2, 141.8, 142.7 | median of 3: **141.8 s** (+1.3% vs rel) | 1,911–1,930 | 8 | matches |
| prof-e93bfb87 + perf on worker 1 | 146.0 (perf attached), 146.9 (perf start failed, no profiler) | single runs | 1,915–1,986 | 9 | matches |
| E1: rel code, migration aggregate off | 15.3, 14.7 | median of 2: **15.0 s** | 200–216 | 1–2 | matches |
| E2: drain patch, default settings | 15.0, 14.2, 15.1 | median of 3: **15.0 s** | 195–218 | 1–2 | matches |

The profiling build is within 1.3% of fast-release, so the profile is representative. The earlier ladder number (138 s on fix1, DataFusion e3d73306) is in line with these.

Correctness: every q78 answer above matches the DuckDB 2.0.1 oracle (`res/duckdb_nl/sf1000/qual/q78.txt`) exactly after digest normalisation.

## Where the 1,915 CPU-s per worker go (default build)

### EXPLAIN ANALYZE, summed over the 4 workers (elapsed_compute, seconds)
Totals: 7,550 operator CPU-s against about 7,650 CPU-s measured by /proc/stat; scan decode is mostly outside elapsed_compute (shown as `time_elapsed_processing`).

| stage (exchange) | operator | default build | E1 (legacy aggregate) | E2 (drain patch) | rows out |
|---|---|---|---|---|---|
| x9 store_sales branch | **partial AggregateExec** | **5,440** (emitting 5,323, aggregating 18) | 121 | 141 | 493M |
| x3 catalog_sales branch | **partial AggregateExec** | **1,411** (emitting 1,362) | 52 | 56 | 258M |
| x6 web_sales branch | **partial AggregateExec** | **373** (emitting 350) | 24 | 24 | 130M |
| x9/x3/x6 | sales ⟕ returns hash join (Right, build = returns) + `IS NULL` filter | 55 + 3 | 55 + 3 | 56 + 3 | 553M / 288M / 145M probe rows |
| x9/x3/x6 | join with date_dim (CollectLeft, 366 keys) | 11 | 11 | 11 | |
| final | FinalPartitioned aggregates: ss + ws together, then cs | 72 + 21 | 77 + 23 | 74 + 23 | 616M + 257M |
| final | ss ⟕ cs (build = cs), ss ⟕ ws (build = ws); Right joins, probe hit rate 0.01% | 71 + 37 | 76 + 41 | 76 + 40 | 486M probe rows each |
| scans | store_sales / catalog_sales / web_sales decode (time_elapsed_processing) | 165 / 14 / 35 | 171 / 15 / 39 | 161 / 14 / 36 | 553M / 289M / 145M rows after the runtime filter |
| | everything else (shuffle readers, filters, projections, returns scans) | ~30 | ~30 | ~30 | |

The per-worker split is even (each worker's store_sales partial aggregate spent 1,334–1,362 s emitting), so this is not skew. Full metrics: [results/reports/2026-11-28-tpcds-q78-opsum.txt](../results/reports/2026-11-28-tpcds-q78-opsum.txt); full EXPLAIN ANALYZE text for all three builds is in S3 (below).

### perf on worker 1 (whole query, -F 199, frame-pointer call graphs, 397,890 samples)
By self time:

| self % | symbol |
|---|---|
| 34.5 | `GroupHashTable<(u64, GroupIndexView)>::retain`, called from `GroupValuesColumn<true>::emit` ← `OrderedAggregateTable<PartialMarker>::next_output_batch` |
| 34.0 | `NullBufferBuilder::append`, called from `MaybeNullBufferBuilder::take_n` ← `PrimitiveGroupValueBuilder<Int64Type, true>` ← the same emit |
| ~13.5 | unresolved libc addresses (`0xa1c30–0xa1c48`; libc was 14.5% of samples by DSO), on the same emit stacks: in practice memmove of the shifted value buffers |
| 3.8 | `MaybeNullBufferBuilder::take_n` |
| 1.4 | `GroupValuesColumn::intern` (actual grouping work) |
| 0.7 | ZSTD decompression (Parquet pages) |
| < 0.5 each | everything else (packed group values, join hash table, mimalloc, kernel) |

By whole stack: 90.2% partial-aggregate drain, 4.1% aggregation intern/update, 1.9% scan and shuffle-write stages, 0.9% shuffle read, 0.5% hash joins, 0.25% kernel/network, 0.16% allocator.

### Timeline on worker 1 (5 s buckets, share of samples; [results/reports/2026-11-28-tpcds-q78-perf-timeline.txt](../results/reports/2026-11-28-tpcds-q78-perf-timeline.txt))
- 0–25 s: the real work. Scans, runtime-filtered Parquet decode, shuffle writes, anti-joins and partial aggregation updates, 16 cores busy. The web and catalog drains start at about 5 s.
- 25–135 s: 95–99% of samples are the drain. Busy cores dip to about 11–12 of 16 around 30–55 s, as the smaller branches finish; at 50 s the final stage's joins briefly appear.
- 135–147 s: final aggregates, the outer joins and the TopK, mostly idle.

So after the first ~25 s the cluster does nothing useful for about 110 s.

## Plan shape, and comparison with DuckDB and ClickHouse
- **Lakeserve** pushes `ss_sold_year = 2000` through all three aggregations onto `date_dim`, and through the outer joins to `ws`/`cs`; the optimized logical plan shows `full_filters=[d_year = 2000]` on all three date_dim scans. The join with date_dim stays above the sales⟕returns join (the SQL order), but the date_dim runtime filter (366 keys) reaches the sales scans: store_sales is read as 553M of 2.88B rows, the year-2000 share, before the anti-join and shuffle. Only the returns sides (288M, 144M, 72M rows) are read whole, which they must be.
- The anti-join is planned as a Right hash join (build = returns) plus `FilterExec: returns key IS NULL`, not as a native anti join. It costs about 58 CPU-s in total, about 7% of the post-fix cost.
- Each branch is one hash shuffle on the two join keys, then a partial aggregate, a shuffle on the three group keys, and the final aggregate. There are no extra repartitions: 9 exchanges for 6 scans and 3 aggregations, and the final joins are co-partitioned on the group keys.
- Group keys are `d_year` (int32), `*_item_sk` and `*_customer_sk` (int64, nullable). They go through `GroupValuesColumn` with null tracking, not a specialised packed path. The sums are `spark_checked_sum` on int (quantity) and decimal sums.
- The partial aggregates reduce nothing: reduction factor 99–100%, because (year, item, customer) is nearly unique per sale. Partial aggregation is pure overhead here.
- **DuckDB 2.0.1** (SF100 Parquet from S3 on the dev box, 32 threads): 1.81 s and 44 CPU-s for the warm EXPLAIN ANALYZE. Plan (`raw` S3 tarball): `d_year = 2000` on all three date_dim scans, the inner join with date_dim *below* a native ANTI hash join, a single-phase hash group by per branch, and two LEFT joins. 149M rows scanned in total. Scaled ×10, that is roughly 440 CPU-s for SF1000 on one node, against Lakeserve's ~820 CPU-s after the fix, which also pays for shuffles.
- **ClickHouse**: not run (no box launched). Its published 20.6 s on 64 cores bounds its CPU at about 1,300 CPU-s.

## Ranked fix candidates (expected saving from this profile)

| # | change | evidence | expected saving at SF1000 / 4 workers | risk, scope |
|---|---|---|---|---|
| 1 | **Make the ordered aggregate drain linear.** After input ends, emit all groups once (`EmitTo::All`) and slice, as E2 does. Better still, fix `clamp_emit_to`'s `EmitTo::All → EmitTo::First(batch_size)` rewrite, or make `GroupValuesColumn::emit(First(n))` avoid shifting and rehashing the remainder, so every ordered stream benefits (partial and final). | E2 measured: 140 → 15.0 s, about 1,915 → 205 CPU-s per worker, same answer | **−89% CPU, −125 s wall** on q78 | Low. One function in the DataFusion fork (also an upstream DataFusion path: the code came from apache/datafusion#23181). Watch the transient memory of one large state batch; `take_state_batch` is already the path used under memory pressure. Add a test with millions of groups under a constant ordered key. |
| 2 | **Do not treat a constant group-by prefix as an ordering** (choose `InputOrderMode::Linear` when every sorted key is a literal-equal constant). This brings back the partial-aggregation skip probe, which would fire here (ratio ~1.0). | Partial aggregates still cost 221 CPU-s (E2) and reduce nothing; their shuffled states are as large as the raw rows | about 150–200 of the ~820 remaining CPU-s (**~20–25%**) | Low to medium. Planner/equivalence change in the aggregate input-order detection. |
| 3 | **Semi-join reduction of the ss branch** by the ws ∪ cs keys. The WHERE clause requires a match in ws or cs, and only 0.01% of ss groups match, so ss rows could be bloom-filtered on (year, item, customer) before its aggregation and shuffle. This extends Lakeserve's existing `lakeserve.optimizer.predicate_transfer`. | ss partial (141) + final (74) aggregates + both outer-join probes (116) ≈ 330 operator CPU-s | up to **~40% of the remaining CPU** | High. It needs predicate derivation through `coalesce(..)>0 OR ..` over outer joins, and it serialises ws/cs before ss. |
| 4 | **Plan `LEFT JOIN … WHERE right_key IS NULL` as a native anti join** (DuckDB does). | 58 CPU-s in join + filter; avoids materialising matched rows and the null column | ~10–20 CPU-s (~2%) | Low. Logical rewrite. |
| 5 | **Specialised packed key for (int32, int64, int64) group keys**, a 128-bit packed key instead of `GroupValuesColumn` with null builders. | Intern/update is about 30% of the remaining aggregate time | ~30–50 CPU-s (~5%) | Medium. Nullable keys need a validity bit. |
| 6 | Join date_dim before the anti-join | The runtime filter already gives the scan the same cut | ~0 | — |

Fix 1 alone puts q78 ahead of ClickHouse (15 s against 20.6 s at matched price). Fixes 2–5 would bring CPU close to DuckDB's single-node cost.

## Does the drain bug hit other statements?
An EXPLAIN scan of all 103 qualification statements at SF1000 found 17 with an ordered partial aggregate: q04, q11, q24a/b, q31, q39a/b, q42, q44, q49, q52, q64, q66, q74, q75, q76 and q78. Single-run A/B (SF1000, 4 workers, seconds; CPU-s summed over workers):

| q | prof, default | E2 patch, default | E2, migration aggregate off |
|---|---|---|---|
| q04 | 26.8 / 1,441 | 21.7 / 1,314 | 23.1 / 1,356 |
| q11 | 11.0 / 663 | 10.9 / 662 | 12.2 / 690 |
| q24a | 6.2 / 278 | 5.2 / 250 | 5.3 / 264 |
| q24b | 2.3 / 125 | 2.5 / 138 | 3.5 / 175 |
| q31 | 4.2 / 245 | 3.9 / 224 | 3.8 / 218 |
| q39a | 2.9 / 45 (first after restart) | 0.8 / 13 | 0.7 / 13 |
| q39b | 2.4 / 40 (first after restart) | 0.4 / 12 | 0.4 / 12 |
| q42 | 0.9 / 51 | 0.9 / 50 | 0.9 / 50 |
| q44 | 30.0 / 84 | 34.6 / 85 | 35.8 / 62 |
| q49 | 4.9 / 228 | 4.2 / 173 | 3.7 / 176 |
| q52 | 1.1 / 53 | 1.1 / 61 | 1.4 / 85 |
| q64 | 10.1 / 567 | 9.1 / 450 | 9.8 / 507 |
| q66 | 2.0 / 76 | 1.4 / 55 | 1.3 / 53 |
| q74 | 7.4 / 445 | 8.8 / 516 | 8.2 / 482 |
| q75 | did not finish in 55 min (see anomalies) | 52.8 / 402, then 49.9 / 390 | **failed**: memory limit (below) |
| q76 | not run | 3.8 / 176 | 2.9 / 157 |

Only q78 has the pathological case, millions of groups under a constant ordered prefix. The other differences are within single-run noise; q04 may gain about 15% and needs repeats. q44's 30–35 s is the known coordinator-collected join that lakeserve#367 fixes; this build does not include #367.

**Correctness of these runs:** answers on the E2 build are byte-identical to the published Lakeserve answers for q49, q74, q75 and q76. Against the oracle, q74 and q76 match the NULLS-FIRST DuckDB run (`duckdb_sp`). q75 matches: both are empty at SF1000 qual; my script's `oracle_match=false` for q75 is an artefact of the empty file. q49 is the known decimal-division semantics case. The other 12 match exactly.

## Anomalies and failures (reported, not fixed)
1. **q75 did not finish (>55 min) on the default main build** in the A/B session, after 14 earlier statements in the same session. The coordinator sat at about 3.3 cores busy, and its log shows `memory above the hard limit: cancelled the query that holds the most, 9.5 GB` shortly after q75 started. I killed it by restarting the servers. A fresh rerun on the same unpatched build (rel-e93bfb87) finished in 51.0 s, and on E2 in 49.9 and 52.8 s, so I could not reproduce it or attribute it. It looks like a stuck query after a memory cancel or rerun on the coordinator; it is worth a separate look.
2. **q75 fails with `enable_migration_aggregate = false`**: `Failed to reserve memory for sort during spill: Resources exhausted: the query needs more than its memory limit of 3.8 GB (8.6 MB requested by GroupedHashAggregateStream[14], 3.8 GB held)`, after 63 s. **So the E1 setting is not a safe global workaround**; fix the drain instead.
3. The coordinator logged `not distributing a plan that fails the sanity check once cut` for a TopK plan (`SortPreservingMergeExec … fetch=100`) during the A/B sessions; I did not identify the statement and did not investigate.
4. q23b at SF1000 (known wrong answers since #364) was not run here.

## Caveats
- One profiled worker and one perf run (fp call graphs; Rust std frames are present, but libc memmove frames are unresolved because the report was symbolised on the dev box). The EXPLAIN ANALYZE totals from all four workers agree with it.
- The A/B of the other 16 statements is a single run per cell, so treat differences below about 20% as noise.
- E1/E2 are experiments, not proposed benchmark settings. Published q78 numbers stay as recorded until a fix lands on main.
- The DataFusion fork head (7473479b) is one commit (#125, single-aggregation spilling) ahead of the ladder's e3d73306; q78 time is the same as on the ladder build.

## Raw data
- In [results/reports/](../results/reports/):
  - `2026-11-28-tpcds-q78-runs.csv` (q78 runs with per-node CPU)
  - `2026-11-28-tpcds-q78-abq.csv` (other-statement A/B)
  - `2026-11-28-tpcds-q78-opsum.txt` (per-operator sums, all builds)
  - `2026-11-28-tpcds-q78-perf-self.txt`, `-perf-cats.txt`, `-perf-timeline.txt`
  - `2026-11-28-tpcds-q78-ordered-scan.txt`
  - `2026-11-28-tpcds-q78-e2-drain.diff`
- In the raw-data release ([raw/MANIFEST.csv](../raw/MANIFEST.csv)):
  - `2026-11-28-tpcds-q78-perf-incl.txt`
  - `2026-11-28-tpcds-q78-flamegraph-w1.svg` (full names) and `-flamegraph-w1-short.svg` (generics stripped)
  - `2026-11-28-tpcds-q78-perf.folded.gz`
- In S3, s3://lakeserve-bench-289473115160-usw2/tmp/embb113-q78/perf/:
  - `q78-sf1000-w1-perf.data` (114 MB; needs the prof-e93bfb87 binary, build-id 77fbeeb0b18a88e8ede9297a851a69bdac66673e)
  - `q78-sf1000-w1.folded`
  - `q78-explain-plans.tgz` (EXPLAIN / EXTENDED / ANALYZE for rel, E1 and E2, all-statement EXPLAINs, DuckDB plan and profile)
- Binaries: s3://lakeserve-bench-289473115160-usw2/tmp/embb113-q78/bin/{rel,prof,e2-drain}-e93bfb87/.

## Spend (list price)
- Cluster: 4× m8gd.4xlarge + m8gd.xlarge at $3.92/h, 23:20 → 01:21 UTC (terminated and verified), 2.0 h: **about $7.9**.
- Dev box share: about 0.5 h of m8gd.8xlarge for three builds, DuckDB and perf processing, at $1.845/h: **about $0.9**.
- **Total: about $8.8** of the $20 stream budget. S3 storage of the artefacts is negligible.
