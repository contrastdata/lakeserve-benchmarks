# Scripts of the 2026-11-28 cold-fairness audit

Backs [reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md](../../../reports/2026-11-28-tpcds-cold-fairness-nvme-cold.md) (REPRODUCE.md entry E2, column "main before the changes"). This run introduced the NVMe-cold and reuse-off steps and the fair cold protocol that the later `rung.sh` reuses.

These are the files the run used, recovered from its private archive. Only these substitutions were made: the AWS account ID in bucket names became `${BENCH_BUCKET}`; subnet and security-group IDs, the client and coordinator IPs and internal paths became environment variables; an internal AWS profile, ticket IDs and staff names were removed; tag and resource-name prefixes taken from the ticket ID became `bench-`. No logic was changed.

| File | Runs on | Role |
|---|---|---|
| `cluster.sh` | driver host | launches and terminates the 4-worker cluster; `publish`/`use` switch builds |
| `client-ud.sh` | client (user data) | Python venv with httpx, duckdb, pyspark-client 4.1.4, pyarrow, pandas |
| `coldfair.sh` | client | the protocol: `s3cold`, `warm`, `nvmecold`, `warmnoreuse`, with counter scrapes |
| `drive.sh` | driver host | per build in `BUILDS`: SF100 then SF1000 (`warmnoreuse` on fix1 only) |
| `handoff.sh` | driver host | after fix1's SF1000, stops `drive.sh` and runs `BUILDS=main ./drive.sh` |
| `rep.sh` | driver host | after `DRIVE-DONE`, the second sample of fix1's S3-cold and NVMe-cold (config `fix1r-w4`) |
| `tpcds_bench.py` | client | the harness revision this run used (see below) |
| `oracle_check.py` | client | each kept answer against the oracle in either NULL order (reads `/opt/bench/oracle`) |
| `analyze.py`, `perq.py` | driver host | geomeans over the statements ClickHouse answers, S3 counters, per-statement table |

`tpcds_bench.py` sha256 before the substitutions: `d8940ebed7a1c1c964dbe4ee14779e6aa8179a8135c14948499511779e2f7cc3`, the same file as the 2026-11-29 candidate run and the 2026-11-30 main refresh. `coldfair.sh`'s `warmnoreuse` step sets `LS_REUSE_OFF`, which makes the harness run `SET lakeserve.reuse.enabled = false` per session.

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `BENCH_BUCKET` | cluster.sh, drive.sh, rep.sh | bucket with the Iceberg tables and the binaries (`tmp/bench-cold/bin`) |
| `SUBNET`, `CLUSTER_SG`, `EXTRA_SG` | cluster.sh | subnet; security group shared by the cluster's members; one more group every instance joins |
| `LAKESERVE_RELEASE_ROOT` | cluster.sh | directory with `infra/aws/images/lakeserve/VERSION` and `SHA256SUMS` (read at start; used only without `BINARY_S3`) |
| `CLIENT_IP` | drive.sh, handoff.sh, rep.sh | the bench client's public IP |
| `COORD_IP` | analyze.py | the coordinator's private IP, to tell its counters from the workers' |
| `PUB_DIR` | analyze.py, perq.py | the published runs compared against, in the layout of the time: `runs/ec2/clickhouse-sf*-m8gd16.jsonl`, `runs/client/lakeserve-sf100-fix1-w4.jsonl`, `runs/client/lakeserve-sf1000-fix1-w4r.jsonl` |

The client is prepared by hand: `/opt/bench` holds `coldfair.sh`, `tpcds_bench.py`, `queries/lakeserve`, `nodes.txt` (coordinator first, then the workers) and `ls.env` (`LAKESERVE_URL`, `LAKESERVE_PASSWORD`, `LAKESERVE_BUILD`).

## Run order

```sh
cd scripts/runs/2026-11-28-tpcds-cold-fairness-nvme-cold
export BINARY_S3=s3://$BENCH_BUCKET/tmp/bench-cold/bin
WORKERS=4 WORKER_TYPE=m8gd.4xlarge COORD_TYPE=m8gd.xlarge SPOT=1 ./cluster.sh launch
./cluster.sh publish fix1 lakeserve-fix1; ./cluster.sh publish main lakeserve-main
./drive.sh > drive.log 2>&1 &     # BUILDS defaults to "fix1 main14"; handoff.sh replaces main14 with main
./handoff.sh                      # after fix1 SF1000: stops drive.sh, then BUILDS=main ./drive.sh
./rep.sh                          # after DRIVE-DONE: fix1r S3-cold and NVMe-cold, SF100 then SF1000
# analysis, with runs/ and metrics/ copied from the client into data/
python3 analyze.py data 100 fix1 main fix1r; python3 analyze.py data 1000 fix1 main fix1r
python3 perq.py
# on the client: python3 oracle_check.py /opt/bench/results/<config> SF
```

`drive.sh`, `handoff.sh` and `rep.sh` are the run's own drivers and give its order: per build fix1 then main, SF100 then SF1000, steps `s3cold,warm,nvmecold` plus `warmnoreuse` on fix1, then the `fix1r` sample. The `cluster.sh launch` and `publish` lines and the analysis arguments were not recorded; they follow from the scripts and the record.
