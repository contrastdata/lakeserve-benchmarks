# Scans of many small Iceberg files

Streams for small-file and limited Iceberg scans, measured against `main` on Iceberg tables of
many small files in MinIO, with and without workers and with a fixed delay added to every object
store request. The [study archive](2026-11-24.tar.gz) holds the harness (seeding, the alternating
A/B driver, the summary and the delaying proxy), the raw trials, the fixture descriptors and the
SHA-256 of the measured executables.

## Setup

One Amazon Linux 2023 VM (x86_64, 8 vCPUs, 16 GiB) ran everything: MinIO
(`RELEASE.2025-04-22T22-12-26Z`, built from source, one drive), a Go reverse proxy that sleeps a
fixed time before forwarding each request (`harness/s3delay`), and LakeServe, a coordinator alone
or with one or two workers on the same host. LakeServe planned queries in six partitions. Both
executables were `cargo build --release --locked -p lakeserve` builds of `main` and of the change
rebased on it. Each pair of runs alternated which side went first.

Tables (PyIceberg 0.12, one append per data file, manifests merged as Java Iceberg's merge append
does; `id`, `ts`, `k = id % 1000`, `v`, a 57-byte `payload`):

| Table | Files | Rows per file | File size | Partitioning |
| --- | ---: | ---: | ---: | --- |
| tiny | 10 | 1 | 2 KB | none |
| u64 | 64 | 2,000 | 40 KB | none |
| u200 | 200 | 100 | 5 KB | none |
| u2000 | 2,000 | 1,000 | 23 KB | none |
| u500 | 500 | 10,000 | 195 KB | none |
| p500 | 500 | 10,000 | 195 KB | `day(ts)`, 10 days |
| p2000 | 2,000 | 1,000 | 23 KB | `day(ts)`, 20 days |
| big4 | 4 | 500,000 | 8.4 MB | none |

Queries: `SELECT * LIMIT 21` (Spark's `show()`), `SELECT id, k LIMIT 1000`, `LIMIT 21` with a
selective filter (`k = 7`) and with an unselective one (`v < 500`), `count(*) WHERE k = 7`, a
full aggregate (`count(*), sum(k), max(length(payload))`) and a filtered one (`v < 100`). A cold
run starts fresh processes with empty caches; warm runs repeat a query on one cluster. Computed
result reuse was off. Every run checked its rows (limits: count and predicate; aggregates: exact
values), and the aggregates agreed across all runs of both sides.

## Reproduce

```sh
python3 harness/seed.py u200 200 100        # and the other tables, see results/*.json
python3 harness/ab.py --base main --cand branch --pairs 5 --out ab.jsonl \
  --config "workers=1 delay=20ms tables=tiny,u64,u200,big4 cold=1 warm=2"
python3 harness/summary.py ab.jsonl --kind cold
```

`run.py` expects MinIO on 127.0.0.1:59000 with the `demo-access` / `demo-secret-key` credentials
and the built proxy at `harness/s3delay/s3delay`.
