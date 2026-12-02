# Scripts of the 2026-11-30 main refresh

Backs [reports/2026-11-30-tpcds-main-refresh.md](../../../reports/2026-11-30-tpcds-main-refresh.md) (REPRODUCE.md entry E1).

These are the files the run used, recovered from its private archive. Only these substitutions were made: the AWS account ID in bucket names became `${BENCH_BUCKET}`; subnet and security-group IDs, the coordinator IP and internal paths became environment variables or paths relative to this repository; an internal AWS profile, ticket IDs and staff names were removed; tag and resource-name prefixes taken from the ticket ID became `bench-`. No logic was changed.

| File | Runs on | Role |
|---|---|---|
| `cluster.sh` | driver host | launches, grows and terminates the cluster; `publish`/`use` switch builds |
| `client-ud.sh` | client (user data) | Python venv with httpx, duckdb, pyspark-client 4.1.4, pyarrow, pandas |
| `drive.sh` | driver host | steps `client`, `setup`, `use:BUILD`, `rung:...`, `rep:...`, `pull` |
| `rung.sh` | client | one rung: `s3cold`, `warm`, `fuzz`, `nvmecold`, `warmnoreuse`, with counter scrapes |
| `tpcds_bench.py` | client | the harness revision this run used (see below) |
| `compare.py` | client | identical to [harness/compare.py](../../../harness/compare.py) |
| `oracle_check.py` | client | each kept answer against the oracle in either NULL order |
| `analyze.py`, `repan.py`, `mkraw.py` | driver host | summaries, repeat table, raw files |

`tpcds_bench.py` sha256 before the substitutions: `d8940ebed7a1c1c964dbe4ee14779e6aa8179a8135c14948499511779e2f7cc3` (the same file as the 2026-11-29 candidate and 2026-11-28 cold-fairness runs). It differs from the ClickHouse/Databricks revision (`f1eb36f1…`) only in reading `LS_REUSE_OFF`, which makes each session run `SET lakeserve.reuse.enabled = false`; `rung.sh`'s `warmnoreuse` step sets it.

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `BENCH_BUCKET` | cluster.sh, drive.sh | bucket with the Iceberg tables (`tpcds-bench/iceberg`) and the binaries (`tmp/bench-mainref/bin`) |
| `SUBNET`, `CLUSTER_SG`, `EXTRA_SG` | cluster.sh, drive.sh | subnet; security group shared by the cluster's members; one more group every instance joins |
| `LAKESERVE_RELEASE_ROOT` | cluster.sh | directory with `infra/aws/images/lakeserve/VERSION` and `SHA256SUMS` (read at start; used only without `BINARY_S3`) |
| `RAW_DIR` | analyze.py, mkraw.py | directory with `2026-11-29-tpcds-candidate-ladder.jsonl` and `2026-11-29-tpcds-candidate-ladder-perq.csv` (the published run compared against: the first from the raw-data release, gunzipped; the second from [results/reports/](../../../results/reports/2026-11-29-tpcds-candidate-ladder-perq.csv)) |
| `ORACLE` | oracle_check.py | unpacked oracle (default `/opt/bench/oracle`, which `drive.sh setup` fills) |

Also needed, as cluster.sh's header describes: instance profile `lakeserve-node`, key pair `tpcds-bench` with its key at `~/.ssh/tpcds-bench.pem`, the Glue databases from [scripts/infra/ice.sh](../../infra/ice.sh), and the oracle archives in `raw/files/` ([scripts/fetch-raw.sh](../../fetch-raw.sh)).

## Run order

```sh
cd scripts/runs/2026-11-30-tpcds-main-refresh
export BINARY_S3=s3://$BENCH_BUCKET/tmp/bench-mainref/bin
WORKERS=4 WORKER_TYPE=m8gd.4xlarge COORD_TYPE=m8gd.xlarge SPOT=1 ./cluster.sh launch
./cluster.sh publish main lakeserve-main      # and pub, no119, no103 (build: scripts/infra/build-lakeserve.sh)
./drive.sh client setup use:main
./drive.sh 'rung:1000:main-w4:s3cold,warm,fuzz,nvmecold,warmnoreuse:WARM_PASSES=2+FUZZ_SEEDS=11,23+TIMEOUT=1800'
./drive.sh 'rung:100:main-w4:s3cold,warm,fuzz,nvmecold,warmnoreuse:'
./drive.sh rep:1000:q11,q14b,q22,q23a,q24b,q28,q42,q47,q59,q74,q79:qual:2:main,pub,no119,no103
./drive.sh rep:100:q04,q11,q23a,q42:qual:2:main,pub
./drive.sh pull
python3 analyze.py pulled/x
python3 repan.py pulled/x/runs/lakeserve-sf1000-rep.jsonl pulled/x/runs/lakeserve-sf100-rep.jsonl
python3 mkraw.py pulled/x OUT
# on the client, per SF and kept-answer directory:  python3 oracle_check.py /opt/bench/results/<config> SF
```

The protocol, SF order, statements and repeat sessions are those of the record. The exact `drive.sh` arguments were not recorded; the ones above follow from the record, from `rung.sh`/`drive.sh` and from the config, run and statement names in [results/statements/2026-11-30-tpcds-main-refresh.csv](../../../results/statements/2026-11-30-tpcds-main-refresh.csv). `analyze.py` reads `nodes.txt` (written by `drive.sh`) to tell the coordinator's counters from the workers'.
