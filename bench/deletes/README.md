# Delete manifests of selective Iceberg scans

A scan of a merge-on-read table reads only the delete manifests whose partition summaries and
sequence numbers allow a delete for the data files it selected, concurrently, through the
manifest cache. Before, a scan that selected any file read every delete manifest of the snapshot,
one at a time, to build the snapshot's index of every delete file.

## Workload

`crates/lakeserve-iceberg/src/datasource/scan/delete_manifest_bench.rs` builds three tables in an
in-memory store that adds a latency to every GET and counts GETs and bytes:

- large: 256 identity partitions of `p`, each appended by a commit of its own (one data
  manifest and one Parquet file of 2,000 rows), then given a delete commit of file-scoped
  position deletes of 2% of its rows. Every fourth partition also has an equality delete of 10
  IDs, and the table has one global equality delete of 3 IDs under its earlier unpartitioned
  spec: 256 data manifests and 321 delete manifests.
- small: the same with 4 partitions (5 delete manifests).
- spark: the large table's appends, then one delete commit of all partitions as a Spark `MERGE`
  writes it: one delete manifest of 4,096 partition-scoped position delete files, 16 of each
  partition; then small delete commits of partitions 0 to 3, one manifest each.

Each case starts from an empty metadata cache and runs its scans in order on one cache:

| Case | Scans |
| --- | --- |
| `selective` | `p = 7` cold, `p = 7` again, then `p = 130` |
| `selective_one_target` | `selective` with one target partition |
| `full` | all partitions, twice |
| `selective_after_full` | all partitions, then `p = 7` |
| `selective_prefetch` | `p = 7` with `manifest_prefetch` on, a 3 s pause, then `p = 130` |
| `small_selective`, `small_full` | the small table, `p = 2` and all partitions, twice each |
| `spark_warm` | the spark table: `p = 100` cold, then each of `p = 101` to `116` (`warm_other`), `p = 1` to `3` (`warm_other_small`, with delete commits of their own) and `p = 101` again (`warm_same`) |
| `spark_small_cache` | `spark_warm` with a 64 KiB manifest cache, smaller than its delete manifest of every partition |
| `spark_full` | the spark table, all partitions, twice |

Every scan checks the count and sum of `v` of each partition against the rows that the table's
deletes leave, and prints a digest of them; `ab.py` compares the digests of the two sides.

## Running

```text
cargo test --profile fast-release -p lakeserve-iceberg --lib --no-run   # in each checkout
bench/deletes/ab.py BASE_BIN CAND_BIN OUT_DIR 10,0,20 5 3
```

`ab.py` alternates the two binaries over 5 runs per side and latency, each running every case 3
times, and reports medians and p95 over the samples of each side and scan (15 per scan, 240 for
the 16 scans of `warm_other`). With 0 runs it summarizes the runs in `OUT_DIR` again.

## Results

`origin/main` at 5478bd51 against this change, `fast-release` test binaries, 8 vCPUs, the store
in the process. Medians and p95 in ms; GETs and KiB are medians. Every scan of both sides
returned the expected rows, with equal digests.

| GET latency | Case, scan | Base p50 / p95 | Change p50 / p95 | GETs | KiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 10 ms | `selective` cold | 4002.6 / 4036.9 | 156.5 / 160.1 | 333 → 14 | 1144 → 74 |
| 10 ms | `selective` warm, same partition | 92.8 / 94.0 | 92.5 / 93.1 | 8 → 8 | 30 → 30 |
| 10 ms | `selective` warm, another partition | 81.7 / 83.1 | 94.0 / 95.5 | 7 → 8 | 63 → 67 |
| 10 ms | `selective_prefetch`, another partition | 69.6 / 80.1 | 69.8 / 71.3 | 6 → 6 | 60 → 60 |
| 10 ms | `selective_one_target` cold | 3994.7 / 4052.1 | 153.6 / 156.2 | 333 → 14 | 1144 → 74 |
| 10 ms | `full` cold | 4302.2 / 4362.1 | 703.8 / 719.1 | 2411 → 2411 | 15242 → 15242 |
| 10 ms | `full` warm | 146.4 / 152.7 | 145.3 / 153.3 | 953 → 953 | 7490 → 7490 |
| 10 ms | `selective_after_full`, selective | 92.7 / 93.2 | 92.6 / 92.8 | 8 → 8 | 30 → 30 |
| 10 ms | `small_selective` cold | 211.7 / 212.6 | 150.8 / 152.7 | 18 → 14 | 57 → 43 |
| 10 ms | `small_selective` warm | 92.4 / 92.8 | 92.1 / 92.9 | 8 → 8 | 30 → 30 |
| 10 ms | `small_full` cold | 246.0 / 247.5 | 185.7 / 186.8 | 54 → 54 | 162 → 162 |
| 10 ms | `spark_warm` cold | 188.3 / 200.9 | 135.7 / 153.3 | 58 → 54 | 352 → 338 |
| 10 ms | `spark_warm` `warm_other` | 82.0 / 82.9 | 81.9 / 83.1 | 52 → 52 | 77 → 77 |
| 10 ms | `spark_warm` `warm_other_small` | 82.1 / 83.8 | 94.1 / 95.9 | 55 → 56 | 78 → 81 |
| 10 ms | `spark_warm` `warm_same` | 23.9 / 24.1 | 24.0 / 24.5 | 2 → 2 | 29 → 29 |
| 10 ms | `spark_small_cache` `warm_other` | 81.9 / 83.4 | 82.2 / 83.6 | 52 → 52 | 77 → 77 |
| 10 ms | `spark_full` cold | 534.6 / 541.8 | 487.5 / 521.6 | 13330 → 13330 | 19877 → 19877 |
| 10 ms | `spark_full` warm | 50.8 / 53.9 | 52.3 / 60.4 | 512 → 512 | 7358 → 7358 |
| 0 ms | `selective` cold | 125.1 / 138.5 | 8.8 / 10.9 | 333 → 14 | 1144 → 74 |
| 0 ms | `selective` warm, same partition | 1.4 / 1.8 | 1.6 / 2.1 | 8 → 8 | 30 → 30 |
| 0 ms | `selective` warm, another partition | 2.4 / 2.5 | 2.9 / 3.4 | 7 → 8 | 63 → 67 |
| 0 ms | `full` cold | 203.4 / 277.6 | 122.5 / 148.8 | 2411 → 2411 | 15242 → 15242 |
| 0 ms | `full` warm | 35.4 / 41.8 | 35.7 / 47.0 | 953 → 953 | 7490 → 7490 |
| 0 ms | `spark_warm` `warm_other` | 2.0 / 2.8 | 2.1 / 3.1 | 52 → 52 | 77 → 77 |
| 0 ms | `spark_small_cache` `warm_other` | 2.0 / 3.0 | 2.0 / 3.1 | 52 → 52 | 77 → 77 |
| 0 ms | `spark_full` warm | 31.8 / 38.3 | 33.8 / 39.8 | 512 → 512 | 7358 → 7358 |
| 20 ms | `selective` cold | 7382.3 / 7414.7 | 287.3 / 289.8 | 333 → 14 | 1144 → 74 |
| 20 ms | `selective` warm, another partition | 152.7 / 153.9 | 174.5 / 175.5 | 7 → 8 | 63 → 67 |
| 20 ms | `full` cold | 7905.5 / 7976.3 | 1282.4 / 1291.7 | 2411 → 2411 | 15242 → 15242 |
| 20 ms | `spark_warm` `warm_other` | 152.5 / 153.8 | 152.5 / 153.9 | 52 → 52 | 77 → 77 |
| 20 ms | `spark_small_cache` `warm_other` | 152.5 / 153.8 | 152.6 / 154.3 | 52 → 52 | 77 → 77 |
| 20 ms | `spark_full` warm | 74.2 / 81.4 | 76.3 / 81.1 | 512 → 512 | 7358 → 7358 |

The warm `spark_full` and 0 ms warm `selective` differences are within noise. Six more alternating
runs of 5 warm `spark_full` scans each at 0 ms gave per-run medians of 33.4 to 39.1 ms for the
base and 32.8 to 47.2 ms for the change (medians of the runs 36.7 and 36.4). Five runs of 10 warm
`selective` and `small_selective` scans gave 1.49 to 1.89 ms and 1.31 to 1.94 ms for the base,
and 1.47 to 1.88 ms and 1.16 to 1.59 ms for the change.

The one slower scan is the first scan of another partition with delete manifests of its own on a
cache that a selective scan warmed (`selective` warm, another partition; `warm_other_small`): the
base read every delete manifest in the first scan, and this change reads the new partition's
delete manifest then, one more round trip. Data manifests already load the same way by default;
with `manifest_prefetch`, which now loads delete manifests too, the scan is as fast as the base's.
A delete manifest that spans every partition is read once per snapshot and kept with it, as the
base keeps its index of every delete file, so scans of other partitions do not read it again,
even through a manifest cache too small to hold it (`spark_small_cache`).

Delete manifests are read 16 at a time, the concurrency of data manifests. A sweep of the cold
`full` case at 10 ms per GET (321 delete manifests, 2 runs of 2 each):

| Concurrency | 1 | 4 | 8 | 16 | 32 | 64 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `full` cold, ms | 4,310 | 1,420 | 940 | 700 | 578 | 518 |

The check of manifests whose summaries span several partitions compares partition values: with
10,000 selected partitions and 2,000 such manifests that hold none of them, 1M comparisons took
15 ms, 4M 77 ms and all 40M 540 ms; past 1M (`COMPARISON_BUDGET`) the rest are read unchecked.
