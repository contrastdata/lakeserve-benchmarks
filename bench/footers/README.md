# Narrow projections of wide Parquet files

A scan of 2 columns of a file of 1,000 columns paid for the width of the file at each opening:
it loaded and decoded the page index of every column chunk after copying the metadata of every
column chunk of the cached footer, and the scan's storage reader looked at every column chunk to
find the file's Bloom filters and page index. With the change, the scan loads the page index of
the columns it reads, of the row groups it reads, reading ranges within 1 MiB of each other as
one, and attaches it to the cached footer without a copy. The scan's reader learns which reads
are of metadata from the Parquet readers instead of building an index of where the metadata is.
Planning's Bloom filter probing (`RecordingReader` in `lakeserve-common-datafusion/src/scan/bloom.rs`)
still builds a per-file list of Bloom filter locations. Footers are still decoded and cached
whole: see below.

## Method

`crates/lakeserve-storage/tests/wide_footers.rs` is an ignored test.

**Files.** It writes `WIDE_FILES` files of `W` columns: Int64 and string, alternating. Column
`c0` counts rows and has a Bloom filter. arrow-rs writes them with a page index. Two shapes:

* **many small row groups**: 4 files, 48 row groups of 128 rows, pages of 16 rows;
* **realistic**: 2 files, 2 row groups of about 128 MB (14,000 rows at 1,000 columns, 140,000
  at 100), pages of up to 1 MiB.

**Path.** Each scan plans the files as an Iceberg scan does: `plan_parquet_files`, with the
per-file hint Iceberg gives when the non-data bytes are under 1 MiB. It then reads them through
Lakeserve's reader factory and the block cache on local XFS. The store is in memory, behind
`object_store`'s `ThrottledStore` at 5, 10 or 20 ms and 200 MB/s per GET. The scans use
Lakeserve's default Parquet options: page index and Bloom filters on, 64 KiB metadata hint,
adaptive row filters.

**Queries:**

* `narrow`: `c0, c1`, no filter;
* `range`: `c0, c1` of 16 rows of `c0` within one row group, so the page index prunes;
* `point`: `c0, c1` of one value of `c0`, so Bloom filters and the page index prune;
* `full`: every column, no filter (control);
* `range-half`, `range-fifth`: the `range` filter, projecting every other column and every
  fifth column (500 and 200 of 1,000);
* `scatter`, `scatter-half`, `scatter-fifth`: 4 rows in each row group of each file (an `OR` of
  ranges), so no row group is pruned and the page index of every row group is read, projecting
  `c0, c1`, every other column or every fifth.

**Runs.** Each run scans with new caches (`cold`), then 3 more times (`warm`). `ab.py`
alternates the base and candidate binaries, 5 pairs unless stated otherwise. It reports medians
and p95 of:

* wall time;
* process CPU time;
* allocations (a counting wrapper of mimalloc);
* GET requests and bytes;
* the footer cache's estimate of its size.

Every row of every run returned the same rows and checksum on both sides.

```
WIDE_DATA=/tmp/wide TMPDIR=$PWD/target/tmp cargo test --profile fast-profiling \
  -p lakeserve-storage --test wide_footers -- --ignored --nocapture
BASE=... CAND=... bench/footers/ab.py OUT 5 -- WIDE_WARM=3
```

**Environment.** 8 vCPU Intel Xeon at 2.5 GHz (a shared cloud VM), 16 GB, Amazon Linux 2023.
`fast-profiling` builds of Lakeserve `1969a573`:

* base: the forks at DataFusion `77441c052` and arrow-rs `d6205d02a`;
* change: this change with contrastdata/datafusion#109 and arrow-rs `7bf27d0ee` +
  contrastdata/arrow-rs#10.

## Results

Medians, base → change (p95 in parentheses), many small row groups, 10 ms per GET:

| Columns | Query | State | Wall ms | CPU ms | Allocations | GET MB |
|---:|---|---|---|---|---|---|
| 1,000 | range | cold | 309.7 → 216.1 (392.5 → 219.5) | 295.3 → 185.6 | 1,185k → 673k | 35.4 → 22.6 |
| 1,000 | range | warm | 107.7 → 43.2 (137.3 → 50.7) | 122.0 → 47.8 | 566k → 62k | 0 |
| 1,000 | point | cold | 347.8 → 273.2 (392.2 → 297.7) | 310.3 → 233.4 | 1,176k → 673k | 35.4 → 22.7 |
| 1,000 | point | warm | 100.0 → 40.2 (110.5 → 52.0) | 112.9 → 45.4 | 566k → 61k | 0 |
| 1,000 | narrow | cold | 215.1 → 214.3 (269.9 → 217.3) | 252.2 → 238.7 | 725k → 724k | 35.6 → 35.6 |
| 1,000 | narrow | warm | 46.3 → 44.1 (54.3 → 51.6) | 82.1 → 67.4 | 89k → 89k | 0 |
| 1,000 | full | cold | 3,673 → 3,759 (4,283 → 4,114) | 9,134 → 8,927 | 12,157k → 12,195k | 303.2 → 303.0 |
| 1,000 | full | warm | 2,941 → 2,987 (3,277 → 3,421) | 7,004 → 7,109 | 10,889k → 10,892k | 0 |
| 500 | range | cold | 208.6 → 133.7 (227.3 → 160.2) | 164.8 → 91.4 | 593k → 340k | 17.7 → 11.4 |
| 500 | range | warm | 48.6 → 17.7 (62.6 → 22.2) | 55.1 → 20.4 | 285k → 33k | 0 |
| 500 | narrow | warm | 23.2 → 21.5 (29.3 → 26.3) | 42.6 → 41.5 | 62k → 62k | 0 |
| 100 | range | cold | 80.0 → 72.8 (81.7 → 75.4) | 30.4 → 25.9 | 123k → 73k | 3.7 → 3.2 |
| 100 | range | warm | 9.1 → 3.5 (12.7 → 4.1) | 10.5 → 4.4 | 61k → 10k | 0 |
| 100 | narrow | warm | 7.9 → 7.6 (8.7 → 9.4) | 18.9 → 19.6 | 38k → 38k | 0 |
| 10 | range | cold | 30.8 → 31.7 (32.8 → 35.6) | 8.5 → 9.2 | 31k → 31k | 0.9 → 0.9 |
| 10 | range | warm | 0.8 → 0.8 (1.0 → 1.1) | 1.2 → 1.3 | 4k → 4k | 0 |
| 10 | narrow | cold | 40.0 → 40.7 (43.0 → 44.7) | 32.7 → 35.5 | 41k → 41k | 4.0 → 4.0 |
| 10 | narrow | warm | 4.8 → 4.7 (5.8 → 5.8) | 12.8 → 12.8 | 33k → 33k | 0 |
| 10 | full | cold | 61.7 → 63.7 (76.2 → 72.2) | 86.7 → 85.8 | 133k → 133k | 4.0 → 4.0 |
| 10 | full | warm | 19.3 → 18.8 (25.3 → 22.4) | 50.2 → 49.5 | 124k → 124k | 0 |

The rows for 10 columns are from 11 pairs; the `full` rows for 10 columns are from 21 pairs. The
cold median of that control moved between 0.95x and 1.10x from run to run, and its warm median
between 0.93x and 1.06x, with the same allocations and the same or less CPU; it is noise. The
footer cache held the same bytes on both sides: 21 MB per file of 1,000 columns.

Wide filtered projections of 1,000 columns, at 5 and 20 ms per GET:

| Query | State | 5 ms: wall ms | 20 ms: wall ms | GETs (both) |
|---|---|---|---|---|
| range-half | cold | 338.5 → 250.7 (398.1 → 323.4) | 411.5 → 312.2 (432.2 → 344.4) | 17 → 15 |
| range-half | warm | 109.8 → 57.4 (128.1 → 74.8) | 114.2 → 52.9 (147.3 → 64.4) | 0 |
| range-fifth | cold | 307.9 → 222.2 (322.5 → 257.0) | 369.1 → 271.0 (433.9 → 351.1) | 17 → 15 |
| range-fifth | warm | 107.5 → 48.9 (120.6 → 58.0) | 102.8 → 44.0 (142.2 → 53.5) | 0 |
| scatter | cold | 1,046 → 942 (1,401 → 1,161) | 1,219 → 1,003 (1,747 → 1,045) | 220 → 220 |
| scatter | warm | 836 → 755 (1,041 → 836) | 879 → 730 (930 → 837) | 0 |
| scatter-half | cold | 2,170 → 2,295 (2,326 → 2,314) | 3,083 → 2,811 (3,212 → 3,084) | 437 → 437 |
| scatter-half | warm | 1,186 → 1,081 (1,330 → 1,338) | 1,184 → 1,143 (1,429 → 1,404) | 0 |
| scatter-fifth | cold | 1,769 → 1,638 (1,898 → 1,779) | 2,695 → 2,546 (2,994 → 2,826) | 436 → 436 |
| scatter-fifth | warm | 1,059 → 954 (1,169 → 1,159) | 998 → 901 (1,157 → 1,055) | 0 |

The realistic shape is neutral, because a footer and page index this size fit Iceberg's 1 MiB
hint. Planning reads them together and caches the whole page index on both sides, so the scan
finds it loaded. Medians, 10 ms per GET:

| Columns | Query | Cold wall ms | Warm wall ms | Footer cache MB |
|---:|---|---|---|---|
| 1,000 | narrow | 60.1 → 60.6 | 12.9 → 12.9 | 2.4 |
| 1,000 | range | 45.8 → 45.6 | 9.2 → 9.5 | 3.8 |
| 1,000 | point | 43.4 → 44.0 | 9.2 → 9.0 | 3.8 |
| 1,000 | range-fifth | 106.4 → 106.1 | 40.9 → 42.1 | 3.8 |
| 100 | narrow | 83.0 → 81.7 | 33.2 → 32.8 | 0.2 |
| 100 | range | 50.5 → 49.8 | 4.8 → 4.5 | 0.4 |
| 100 | point | 50.9 → 50.5 | 4.6 → 4.4 | 0.4 |
| 100 | range-fifth | 84.5 → 83.6 | 21.6 → 22.2 | 0.4 |

Per file of 1,000 columns and 48 row groups (`microbench.md`):

| Step | Base | Change |
|---|---|---|
| Decode the footer, all statistics | 25.1 ms, 149k allocations | same |
| Decode the footer, statistics of 2 columns only | 21.0 ms, 5k allocations, 20.0 of 21.0 MB | not used |
| Copy the cached footer to attach a page index | 16.0 ms, 48k allocations | 0.00 ms, 5 allocations |
| Attach the whole page index | 78.8 ms, 505k allocations, 62.5 MB with the footer | not used by scans |
| Attach the page index of 2 columns (of 1 row group) | — | 5.9 ms (5.6 ms), 1.4k (0.5k) allocations |

## The coalescing gap

Without coalescing, `scatter-half` (500 of 1,000 columns, every row group) asked for about
48,000 ranges: a probe and a decoder buffer each. Warm, it took 1.6–1.7 s against 1.15 s for
the base's one read of the whole page index, and cold it made 899 GETs against 437. The scan
now reads ranges less than a gap apart as one.

Single runs at 20 ms per GET, cold wall ms (GETs):

| Gap | scatter | scatter-half | range |
|---|---|---|---|
| none | 997 (588) | 3,461 (899) | 303 (15) |
| 64 KiB | 1,004 (588) | 2,954 (626) | 256 (15) |
| 1 MiB | 1,004 (220) | 2,662 (437) | 308 (15) |
| 4 MiB | 1,204 (220) | 2,938 (437) | 264 (15) |
| the whole region | 1,098 (220) | 2,964 (437) | 367 (15, 30.0 MB rather than 22.6) |

At 10 ms, every gap of 4 KiB or more brought `scatter-half` warm back to 1.08–1.16 s. 1 MiB is
`object_store`'s coalescing gap: it makes the base's number of requests where the selected
indexes are dense, and keeps the selective scan's bytes. Reading the whole region, as DuckDB does
when its gap allows, read a third more bytes for the selective scan. So no separate fall-back
threshold is needed: dense selections coalesce into the region on their own.

## The cache policy

**Footers stay decoded and cached whole.** Decoding the statistics of the 2 columns alone saves
16% of the decode and 5% of the memory: the 408 bytes of `ColumnChunkMetaData` of each column
chunk, not their statistics, make up the footer. A projected footer in the cache would make a
later query of other columns either decode the footer again or prune without statistics.
Skipping the column chunks themselves, as ClickHouse 26.11 does (ClickHouse#124364: a skeleton
of chunk offsets, plus the chunks parsed so far), needs a new representation of row group
metadata in arrow-rs (apache/arrow-rs#5855, open).

**Page indexes are not cached partially.** A scan loads the indexes it needs each time it opens
a file: 5.9 ms at 1,000 columns. Keeping the whole page index instead costs 41.5 MB more per
file of 1,000 columns, three times the footer, in a cache of 1/64 of the server's memory. As
before, planning caches the whole page index with the footer when Iceberg's manifest shows that
both take under 1 MiB.

## What remains

**Planning, at every query, still looks at every column chunk of a cached footer:**

* `footer_suffix` and `page_index_range`;
* the scan metadata, which sums the size of every column chunk;
* field matching, which compares every field with every field.

Together these are about 28% of the CPU samples of warm narrow scans of 1,000 columns.

**Elsewhere:**

* DataFusion's `PrefetchPlan::after` looks at every column of each row group it reads (10%).
  The decoder's row filter columns are not in its mask, so it cannot simply look at the
  projection's columns instead.
* The masked page index keeps an entry per column chunk: 5.6 ms of the 5.9 ms above. The
  sparse page index of upstream arrow-rs (apache/arrow-rs#11475) removes it.
* Planning's Bloom filter probing builds its per-file location list.
