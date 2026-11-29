# Union branches on the workers: design note (EMBB-113, stream "union")

Status: implemented on `capy/union-to-workers` at 5f8d6660 (one commit on lakeserve#367's head 2bb9d68d); measured in [the A/B record](2026-11-29-tpcds-union-to-workers-ab.md). Opened as contrastdata/lakeserve#368 (head d0967874, which adds code docs and one test to the benchmarked 5f8d6660), stacked on #367.

## The plan today, and why

The distributed planner (`crates/lakeserve-distributed/src/planner`) cuts a physical plan below gathering nodes (`CoalescePartitionsExec`, `SortPreservingMergeExec`, a hash `RepartitionExec`). The highest subtree that qualifies runs as a stage on the workers; the coordinator runs what is left over a `GatherExec`. Two kinds of stage exist:

- a **leaf stage** splits its scans' files between workers. `UnionExec` is allowed in it (`Split::LeafPerPartition`): a union of scans is just more files.
- an **intermediate stage** runs on every worker over the partitions of the hash exchanges it reads. It allows operators that run partition by partition or need their inputs partitioned by key (partial and partitioned aggregates, partitioned joins, collected joins with a replicated build). It does **not** allow `UnionExec` (`LeafPerPartition` qualifies in an intermediate stage only if the node requires key-partitioned inputs, which a union never does) and it cannot hold a branch that reads files, because its tasks carry no file splits.

So a union with a branch that reads an exchange (a partitioned join, an aggregation, a nested union of those) is in no stage. TPC-DS q75's union branches are `sales LEFT JOIN returns` (partitioned joins), q05's outer union is three channel aggregates and its web branch unions a scan with a partitioned join. DataFusion plans the aggregation above the union as `AggregateExec(FinalPartitioned) <- RepartitionExec(Hash) <- AggregateExec(Partial) <- UnionExec[...]`. The cut tries the stage above the repartition, fails on the union, and descends: it ends up gathering each branch's *join inputs* at their own hash repartitions (`mode=union` gathers), and the coordinator runs the branch joins, the union, the partial and final aggregations and q75's self-join of the 2001 and 2002 aggregates. That is the measured 3.75-of-4-core coordinator and 12% busy workers, and why q75/q05 do not scale with workers.

## What changes

One general rule, `ExchangeUnionBranches` (`planner/exchange_unions.rs`), and one operator, `PartitionedUnionExec` (`partitioned_union.rs`).

1. **Rewrite.** A hash repartition `R = Hash(keys, n)` over a chain of per-partition operators over a `UnionExec` that no leaf stage can hold becomes `PartitionedUnionExec[ Hash(keys, n) <- chain <- branch_i ]`: the exchange is pushed below the union, one per branch, and the chain is copied into every branch. The chain may hold only operators that compute each output partition from the same partition of the union, so that running them per branch yields the same rows (`union_side`): projections, filters, `CooperativeExec`, *partial* aggregates, and hash joins that collect their build side whole (`CollectLeft`, not null-aware) and emit no unmatched build rows (`build_side_not_preserved`), whose probe side is the union. A collected join copied into every branch builds its (small, replicated) build side once per branch. Any other operator between the repartition and the union stops the rewrite. Branches that a leaf stage can hold together (scans, collected joins with small builds, leaf unions) stay together under one exchange, as today. A branch that is itself such a union is rewritten the same way (nested unions).
2. **Operator.** `PartitionedUnionExec` is DataFusion's `InterleaveExec` (partition `i` of the output = partition `i` of every input, so hash partitioning is preserved) without `InterleaveExec`'s check that every input *reports* the same hash partitioning. In a stage its inputs are exchange readers, which own the same exchange partitions but report unknown partitioning, so `InterleaveExec` cannot be rebuilt over them on the coordinator (`bind_stage_inputs`) or the worker (`bind_inputs`, plan decode). Everything else about stage inputs and readers is unchanged; in the coordinator's plan the operator reports and requires `Hash(keys, n)`, so DataFusion's sanity check still verifies the plan after the cut.
3. **Placement.** In the intermediate-stage taxonomy (`portability.rs`) the operator is `Split::KeyPartitioned`: it reads the same partition of exchanges that `co_partitioned` already requires to hash the same key types into the same partitions. The consumer stage (final aggregate, partitioned join, and whatever above it qualifies) is an ordinary intermediate stage reading one exchange per branch; each branch is an ordinary leaf or intermediate producer stage. No change to exchanges, shuffle, tasks or workers.
4. **Runtime filters.** `traced_keys` passes join keys through `PartitionedUnionExec` as it does through `UnionExec`, so a join above a rewritten union still sends its build keys to every branch's producers (#355/#359), and #364's scan-level filters apply per branch exchange. Branches that are collected joins keep their own scan filters.
5. **Partial aggregation.** The partial aggregate moves below the exchange into every branch. Partial aggregation runs per partition and a union's partitions are its branches' partitions, so the rows are the same; the exchange now carries partial states rather than the coordinator receiving raw branch rows.

## When it applies: the cost rule

The rewrite is tried in `distribute` only after the existing placement (with #367's and `PartitionCollectedJoins`'s rewrites) is computed, and only when that placement leaves compute on the coordinator (`coordinator_residue` non-empty). The rewritten plan is cut too, and it replaces the original only if

- the original placement's coordinator computes over more than one exchange's price of gathered rows (`coordinator_input_bytes`: for each gather under an operator other than those that only move, limit, project or finish rows, the stage's estimated output bytes from DataFusion statistics, else the bytes its tasks read of files; a stage with neither counts as unbounded), and
- the rewritten placement leaves no `PartitionedUnionExec` on the coordinator and computes over fewer gathered bytes there.

The price of an exchange is the join-distribution cost model's `costed_join_exchange_bytes` (`EXCHANGE_FIXED_BYTES` = 128 MiB unless configured): "what an exchanged input costs beyond its bytes: a stage boundary, its start on every worker and the pipeline it breaks", measured on four workers. It equals `single_worker_threshold` (128 MiB), the bytes one process handles about as fast as a fan-out. So a small union whose gathered input is estimated under 128 MiB keeps gathering: the coordinator does that work faster than an extra stage boundary costs. Unknown estimates count as large because the risk is asymmetric: a wrongly added exchange on small data costs one stage boundary (tens of milliseconds), while a wrongly kept gather of large data serializes the whole union on one 4-core coordinator (q75: about 45 s at SF1000).

On the SF100 data the gate reads 7.2 GB for q75 and 22.9 GB for q05 (planner debug log on the 2-worker dev cluster), against 128 MiB, and 0 bytes after the rewrite.

Plans that place fully today (a union of scans in a leaf stage, everything else) are not rewritten and are not cut twice; planning cost is unchanged for them.

## Comparable engines

- **Spark**: `UnionExec` is a narrow dependency; a union of branches with their own shuffles runs in the stage that writes the next exchange (`EnsureRequirements` puts the `ShuffleExchange` for the aggregate above the union, and the partial aggregate runs inside each branch's final stage). SPARK-52921 makes `UnionExec` report its children's common partitioning when they share a partitioner (a partitioning-aware union), which avoids re-shuffling when every branch is already hashed alike. Lakeserve's intermediate stages are one task per worker over owned partitions rather than one task per partition, so a union of file-reading and exchange-reading branches cannot share a stage; one exchange per branch is the equivalent.
- **Trino**: `AddExchanges` turns a union into a remote exchange whose sources are the union's branches, and `PushPartialAggregationThroughExchange` pushes the partial aggregation below the union so the remote `REPARTITION` exchange has one source per union branch: each branch fragment hashes its output by the aggregation (or join) keys into the same consumer fragment. This change is that design; `PartitionedUnionExec` is the consumer side of a multi-source exchange, built from Lakeserve's existing one-producer-per-exchange shuffle.
- **DataFusion**: `UnionExec` concatenates partitions; `InterleaveExec` (chosen by `EnforceDistribution` when every child is hashed alike, unless `prefer_existing_union`) unions partition by partition and keeps the hash partitioning. `PartitionedUnionExec` is `InterleaveExec` minus the partitioning check, for inputs whose alignment the distributed planner guarantees.

## Memory and skew

Each rewritten branch adds one exchange (writer buffers on every worker, one stream per producer and consumer partition). q75 goes from 12 per-branch join exchanges plus a coordinator doing everything to 12 + 6 exchanges whose writers carry partial-aggregate states, which are far smaller than the joined rows the coordinator used to receive. Skew is the same as for any hash exchange on the aggregation or join keys: a hot key lands in one partition on one worker, as it would for a non-union aggregation; before the change the whole union landed on the coordinator, the worst case of skew. The final aggregate spills as any partitioned aggregate does (#125). The branches run concurrently, as they did before.

## Interaction with #367 and other rules

- #367 cuts collected joins' build sides into stages; it is orthogonal (no hash repartition above a collected join's build). A union that is the *build* side of a collected join is not addressed here: no exchange sits above it.
- `PartitionCollectedJoins` runs first; the union rule composes on whichever plan placed.
- `NarrowAggregatePartitioning` and the other physical-optimizer rules run before distribution and are unaffected; the rewrite happens on the optimized plan inside `distribute`, like `PartitionCollectedJoins`.
- Join-build and subplan reuse: `PartitionedUnionExec` fingerprints as deterministic (as `InterleaveExec`), so stages that contain it keep their fingerprints.
- It is not a TPC-DS rule: no query names, no plan shapes beyond "hash repartition over per-partition operators over a union".

## Where it applies in TPC-DS

EXPLAIN of all 103 qualification statements on both builds (SF100, 2-worker dev cluster, `lakeserve.reuse.rows = false`): the plans of exactly three statements change, q05, q75 and q77, each from `partial` to `full` placement; the other 100 plans are identical. Of the statements whose coordinator still computes over a union, the gate keeps gathering q80 (40 MB of gathered rows), q49 (68 MB) and q33 (41 MB), all under the 128 MiB exchange price. Three are over it but not rewritten, because their unions are not the shape the rule matches: q14a and q66 (474 MB and 763 MB) have an `InterleaveExec` (DataFusion already interleaves branches hashed alike), and q23a (23 GB) has its union under a global aggregate behind a scalar subquery.

At SF1000 (4 and 16 workers) the plans change for q05, q75 and q80: q80's union is about 40 MB of gathered rows at SF100, under the gate, and over it at SF1000. q77 is rewritten at SF100 and not at SF1000, where it already places differently. All other plans are identical at every scale and worker count measured.

## Measured

See the [A/B record](2026-11-29-tpcds-union-to-workers-ab.md). In summary:

- **Speed.** q75 SF1000 warm goes 51.2 → 8.6 s on 4 workers and 61.3 → 2.4 s on 16. q05 goes 18.3 → 2.1 s and 19.1 → 0.6 s. The coordinator's CPU for q75 at SF1000 drops from about 185 CPU-seconds to under 1.
- **Ladder geomeans** (change/base) range from 0.889 to 0.995 across SF100 and SF1000 at 4 and 16 workers.
- **Answers.** No answer changed.
- **Concurrency** at 16 users has the same throughput (+0.8%) and no errors.
- **sf1 suite.** It is unchanged.

One consistent slowdown remains: q77 at SF100 on 16 workers, by 8–9% (about 10 ms). That is the gate's weak point. The exchange price, 128 MiB, is the existing cost model's constant, measured on 4 workers. A stage boundary costs more on 16 workers, and q77's union (about 400 MB) sits only about 3x over the price. Scaling the price with the worker count would be the principled refinement. It belongs in the join-distribution cost model the join rules share, not in this rule, and it was not done here, to avoid fitting the threshold to one statement.

## Not changed (known gaps)

- An `InterleaveExec` whose branches mix file scans and exchanges (q14a, q66) still gathers its branches. The same per-branch exchange would apply; it is left for a follow-up because no measured statement is coordinator-bound on it.

- Unions directly under a `CoalescePartitionsExec` or a sort-preserving merge (a union at the root, or under a global aggregate) still gather each branch separately; the coordinator then only concatenates or finishes.
- A union as the build side of a collected join.
