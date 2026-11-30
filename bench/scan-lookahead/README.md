# How far scans read ahead of remote object stores

What a scan keeps in flight on small hosts with slow first bytes, measured against `main` on
TPC-H SF10 and on Iceberg tables of many small files in MinIO. The
[study archive](2026-11-25.tar.gz) holds the harness (TPC-H loading through LakeServe, the cold
query driver, the request timeline of the proxy log, the proxy that delays every request and caps
bandwidth), the raw trials and the SHA-256 of the measured executables.

## Setup

One Amazon Linux 2023 VM (x86_64, 8 vCPUs, 16 GiB, no swap). MinIO and the proxy run on two
cores of their own; LakeServe, a coordinator alone pinned with `taskset`, or two workers beside
it, on the rest:

| Shape | Cores | Added per request | Bandwidth cap |
| --- | ---: | ---: | ---: |
| Production-like (m8gd.xlarge) | 4 | 60 ms | 1.875 Gbit/s |
| Larger host | 6 | 20 ms | 4 Gbit/s |
| High bandwidth-delay | 6 | 60 ms | none |
| Small files on workers | 2 workers | 10 ms | none |

Both executables are `--profile fast-release` builds (thin LTO, as the benchmark hosts use) of
`main` and of the change on it; trials alternate between them. TPC-H SF10 was generated with
DuckDB's `tpch` extension and written to Iceberg by LakeServe (`lineitem`: 4 files of 400 MB,
13 row groups each). Each TPC-H query runs cold in fresh processes, or every query in one process
whose cache keeps no scan, so that what the store measured carries over; results are compared by
digest across all trials.

## What limited throughput

On the production-like shape `main` ran the 22 queries at 1.00 Gbit/s, 53% of the cap, much as
production's first pass did (63%). The proxy's timeline (`harness/trace.py`) splits a query into
the requests that plan it (the manifest list, manifests and footers, one round trip after
another, about 0.2 s) and the data phase. In the data phase a scan of `lineitem` held 8 requests
in flight on average, against the 16 of 2 MiB that keep the link busy at 60 ms, and ran at
1.55 Gbit/s; row groups are scanned as units of their own, so the 32 MiB read-ahead within a
unit never applied, and only the files planned ahead deepened the queue: one, as the counting
reader of local sessions hid the block cache's two.

## Reproduce

```sh
python3 harness/tpch_load.py BIN tpch10          # after staging DuckDB's dbgen output in MinIO
python3 harness/tpch_run.py --bin BIN --label x --queries 1,6,19 \
  --delay 60ms --rate 1875000000 --cpus 0-3 --out trials.jsonl
S3DELAY_LOG=1 python3 harness/tpch_run.py ...    # then harness/trace.py on the run's proxy.log
```
