# Filtered LIMIT scans of many small files

How much of a table a filtered `LIMIT` reads, measured against `main` on Iceberg tables of many
small files in MinIO, with and without workers and with a fixed delay added to every object
store request. The [study archive](2026-11-24.tar.gz) holds the harness (seeding, the alternating
A/B driver, the summary, the proxy that delays requests and can cap bandwidth), the raw trials,
the fixture descriptors and the SHA-256 of the measured executables.

## Setup

One Amazon Linux 2023 VM (x86_64, 8 vCPUs, 16 GiB, no swap during the trials), with MinIO
(`RELEASE.2025-04-22T22-12-26Z`, one drive), a Go reverse proxy that sleeps a fixed time before
each request, and LakeServe: a coordinator alone, pinned to four cores with `taskset` for the
small-host trials, or with two workers. Both executables are `cargo build --release --locked`
builds of `main` and of the change; pairs alternate which side runs first. The VM showed up to
8% CPU steal.

| Table | Writer | Files | Rows per file | File size | Bloom filters |
| --- | --- | ---: | ---: | ---: | --- |
| u500 | PyIceberg 0.12 | 500 | 10,000 | 195 KB | none |
| u2000 | PyIceberg 0.12 | 2,000 | 1,000 | 23 KB | none |
| l500 | LakeServe | 500 | 10,000 | 444 KB | `id`, `uid`, `k`, `payload` (LakeServe's default) |
| g3 | LakeServe | 3 | 100,000,000 | 2.07 GB | none |

Queries, each by how many of the files hold the rows it needs:

| Name | SQL | Files that match |
| --- | --- | --- |
| `lim_first` | `WHERE v < 500 LIMIT 21` | every file; the first suffices |
| `lim_1pct` | `WHERE k = 7 AND v < x LIMIT 1` (`x` makes 1% of files match) | 1% |
| `lim_none` | `WHERE payload LIKE '%nomatch%' LIMIT 21` | none, and no statistics rule any out |
| `lookup` | `WHERE uid = '…' LIMIT 1` | one, which Bloom filters single out |

plus unfiltered `LIMIT 21`, `count(*) WHERE k = 7` and a full aggregate as controls. A cold run
starts fresh processes with empty caches; warm runs repeat on one cluster. Computed-result reuse
was off; every run checked its rows, and aggregates agreed across all runs.

## Reproduce

```sh
python3 harness/seed.py u500 500 10000
python3 harness/seed_ls.py BIN l500 500 10000
python3 harness/ab.py --base main --cand branch --pairs 5 --out ab.jsonl \
  --config "workers=0 delay=10ms tables=u500,l500 cold=1 warm=2 queries=lim_first,lim_1pct,lim_none"
BENCH_CPUS=0-3 python3 harness/ab.py ... --config "workers=0 delay=60ms tables=u500 ..."
python3 harness/summary.py ab.jsonl --kind cold
```
