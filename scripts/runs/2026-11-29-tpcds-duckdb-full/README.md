# Scripts of the 2026-11-29 DuckDB 2.0.1 run

Backs [reports/2026-11-29-tpcds-duckdb-full.md](../../../reports/2026-11-29-tpcds-duckdb-full.md) (REPRODUCE.md entries E5 and E6, DuckDB rows). The protocol and harness changes are in [reports/2026-11-29-tpcds-duckdb-design-and-smoke.md](../../../reports/2026-11-29-tpcds-duckdb-design-and-smoke.md).

These are the files the run used, recovered from its private archive. Only these substitutions were made: the AWS account ID became `${BENCH_BUCKET}` in the Parquet location and `AWS_ACCOUNT_ID` (no default) for the Glue catalog; internal paths became environment variables; ticket IDs were removed. No logic was changed.

`bench/` is what ran in `/opt/bench` on both boxes; the other files ran on the driver host or as user data.

| File | Runs on | Role |
|---|---|---|
| `duck-ud.sh` | user data | NVMe RAID0 at `/mnt/nvme`, venv with `duckdb==2.0.1` and httpx |
| `bench/load_native.py` | box | DuckDB's own file from the Parquet in S3 (identical before the substitutions to [scripts/duckdb/load_native.py](../../duckdb/load_native.py), which now also reads `BENCH_REGION`) |
| `bench/duck-ladder.sh` | box | one protocol run in a fresh process, page cache dropped first |
| `bench/p2a.sh` | box A (m8gd.16xlarge) | every step on the matched-price box, one at a time |
| `bench/p2b.sh` | box B (m8gd.48xlarge) | the SF1000 price-ladder runs |
| `bench/diag.py` | box A | wall time, bytes received and `EXPLAIN ANALYZE` for chosen statements |
| `bench/tpcds_bench.py` | box | the harness revision this run used (see below) |
| `bench/conc.py` | box | many users; identical to [harness/conc.py](../../../harness/conc.py) |
| `bench/compare.py` | box or driver | identical to [harness/compare.py](../../../harness/compare.py) |
| `bench/summarize.py`, `bench/an.py` | box or driver | geomeans per run (the 2026-11-29 `summarize.py`; [harness/summarize.py](../../../harness/summarize.py) is a later one that also reads `results/`) |
| `p2an.py`, `p2build.py`, `concan.py`, `vsls.py` | driver host | summaries over both boxes, the per-statement CSV, many-users levels, comparison with Lakeserve |
| `addline-full.py` | driver host | adds the record's line to the results index |

`bench/tpcds_bench.py` sha256 before the substitutions: `575f27b7fe2bca1658bcc881c83a4f1874f86fc8a92fc9015b98f597ae460d7f`. [harness/tpcds_bench.py](../../../harness/tpcds_bench.py) is this file with the `--keep` default changed from `results/` to `answers/`.

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `BENCH_BUCKET` | load_native.py | bucket with the Parquet (`tpcds-bench/parquet/sfSF`) |
| `AWS_ACCOUNT_ID` | tpcds_bench.py (`DUCKDB_STORAGE=iceberg`) | the account whose Glue catalog holds `lakeserve_tpcds_bench_sf*` |
| `WORK_DIR` | p2an.py, p2build.py | the driver host's copy of each box's `/opt/bench`, as `a/` and `b/` |
| `PUB_DIR` | p2build.py | the published files compared against, in the layout of the time (`raw/2026-11-29-tpcds-candidate-ladder-perq.csv`) |
| `SF1_RESULTS_DIR` | p2build.py | results of the sf1 suite (see below) |
| `INDEX_README`, `INDEX_LINE` | addline-full.py | the results index and the line to add |

The harness's `DUCKDB_*` variables are set by the drivers; see [REPRODUCE.md, E5](../../../REPRODUCE.md#e5-duckdb-201-tpc-ds).

## Run order

```sh
# both boxes: duck-ud.sh as user data, bench/* and queries/duckdb in /opt/bench
# box A (m8gd.16xlarge): every TPC-DS step of p2a.sh, in its order
STEPS='load native100 native100r ice100 ice100r icedef100 native1000 native1000r ice1000 ice1000r icedef1000 spill1000 diag conc100n conc100i conc1000n' ./p2a.sh
# box B (m8gd.48xlarge), in parallel with box A's SF1000 steps
./p2b.sh
# driver host, with each box's /opt/bench copied to $WORK_DIR/a and $WORK_DIR/b
python3 p2an.py; python3 p2build.py; python3 concan.py $WORK_DIR/a/runs/conc-duckdb-*.jsonl
python3 bench/compare.py RES duckdb_nl duckdb-<config> SF     # per configuration and scale factor
```

`p2a.sh` and `p2b.sh` are the run's own drivers; with no `STEPS`, `p2a.sh` also runs `sf1`, which runs a separate suite (sf1, with its own `bench.py`, not in this repository) and does not back this record. The `STEPS` line above is `p2a.sh`'s default list without `sf1`; whether the published run set `STEPS` was not recorded. `vsls.py` takes a Lakeserve results file as its argument; its paths point at the smoke run's directory (`smoke/runs/`).
