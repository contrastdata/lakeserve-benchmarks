# Scripts of the 2026-11-29 ClickHouse 26.11.5.8 rerun

Backs [reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md](../../../reports/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8.md) (REPRODUCE.md entries E3 and E6, ClickHouse rows).

These are the files the run used, recovered from its private archive. Only these substitutions were made: the AWS account ID in bucket names and S3 URLs became `${BENCH_BUCKET}` (and the region in S3 URLs `${BENCH_REGION}`); subnet and security-group IDs, server and client IPs and internal paths became environment variables; the VPC CIDR in the server user data is now read from the instance metadata (the runs used their default VPC's CIDR); an internal AWS profile, an internal environment file, ticket IDs and staff names were removed; name prefixes taken from the ticket ID became `bench-`. No logic was changed.

`bundle/` is what was shipped to each client's `/opt/bench`; the other files ran on the driver host or as user data.

| File | Runs on | Role |
|---|---|---|
| `launch.sh` | driver host | one on-demand instance: `launch.sh ROLE TYPE USERDATA` |
| `ud-mt.sh`, `ud-ice.sh`, `ud-client.sh` | user data | MergeTree server (RAID0 at `/var/lib/clickhouse`), Iceberg server (filesystem cache on NVMe), client; both servers install 26.11.5.8 exactly |
| `bundle/ch-load.sh` | MergeTree server | Parquet → MergeTree (identical before the substitutions to [scripts/infra/ch-load.sh](../../infra/ch-load.sh), which now also defaults `BENCH_REGION`) |
| `bundle/ice-ddl.sql` | Iceberg server | `IcebergS3` tables over Lakeserve's Iceberg tables |
| `bundle/chladder.sh` | client | [scripts/drivers/ladder.sh](../../drivers/ladder.sh) plus a keep-cache reset (`lcold`) and counter snapshots |
| `bundle/chcounters.py` | client | one snapshot of S3/cache counters, filesystem-cache size and page cache |
| `bundle/tpcds_bench.py` | client | the harness revision this run used (see below) |
| `bundle/conc.py` | client | the many-users driver, the same file as the 2026-11-29 candidate run's |
| `bundle/compare.py` | client or driver | identical to [harness/compare.py](../../../harness/compare.py) |
| `bundle/summarize.py` | client or driver | geomeans per run (the 2026-11-29 revision; [harness/summarize.py](../../../harness/summarize.py) is a later one that also reads `results/`) |
| `mt-run.sh` | MergeTree client | waits for each load, runs the SF100 and SF1000 ladders and many-users levels |
| `ab.sh` | MergeTree client | the version A/B after `ALLDONE`: 26.11.5.8, 26.11.2.4, 26.11.5.8 |
| `pull.sh`, `pull-ice.sh` | driver host | copy runs and kept answers from the clients |
| `analyze.py`, `perq.py`, `counters.py` | driver host | new against published runs, per-statement table, S3/cache traffic per pass |
| `addindex.py` | driver host | adds the record's line to the results index |

`bundle/tpcds_bench.py` sha256 before the substitutions: `f1eb36f169cb06c49fce1cd96874e54f9bb8ee62c0eb9ee731d3b365e5e14306`. This matches the record's `f1eb36f1…14306`. The 2026-11-29 Databricks rerun used the same file.

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `SUBNET`, `CLUSTER_SG`, `EXTRA_SG` | launch.sh | subnet and the two security groups every instance joins |
| `BENCH_BUCKET`, `BENCH_REGION` | ch-load.sh, ice-ddl.sql | the bucket and region of the Parquet (`tpcds-bench/parquet`) and Iceberg (`tpcds-bench/iceberg`) data. Both files run on the server, so render them first: `envsubst '$BENCH_BUCKET $BENCH_REGION' < bundle/ch-load.sh > /tmp/ch-load.sh` |
| `CH_HOST` | mt-run.sh, ab.sh, chladder.sh | the ClickHouse server's private IP (chladder.sh also needs `CLICKHOUSE_URL=http://$CH_HOST:8123` and `CH_DATABASE`) |
| `MT_CLIENT_IP`, `ICE_CLIENT_IP` | pull.sh, pull-ice.sh | the two clients' public IPs |
| `RERUN_DIR` | analyze.py, perq.py, pull.sh | the earlier published runs: `runs-ec2/clickhouse-sf*-m8gd16.jsonl` (26.11.2.4), `runs-chice/clickhouse-sf*-iceberg.jsonl` (26.11.4.11), `res/duckdb_nl` (the unpacked NULLS LAST oracle) |
| `INDEX_README` | addindex.py | the results index to add the line to |

Instances need the instance profile `lakeserve-node` (S3 read) and the key pair `tpcds-bench` (`~/.ssh/tpcds-bench.pem` on the driver host and the clients).

## Run order

```sh
cd scripts/runs/2026-11-29-tpcds-clickhouse-rerun-26.11.5.8
./launch.sh mt m8gd.16xlarge ud-mt.sh;   ./launch.sh mt-client m8gd.xlarge ud-client.sh
./launch.sh ice m8gd.16xlarge ud-ice.sh; ./launch.sh ice-client m8gd.xlarge ud-client.sh
# each client: bundle/* and queries/clickhouse in /opt/bench
# MergeTree server: rendered ch-load.sh in /tmp, then
/tmp/ch-load.sh 100 > /tmp/ch-load100.log 2>&1
# MergeTree client (mt-run.sh starts the SF1000 load itself)
CH_HOST=<server IP> ./mt-run.sh
CH_HOST=<server IP> ./ab.sh
# Iceberg server
envsubst '$BENCH_BUCKET $BENCH_REGION' < ice-ddl.sql | clickhouse-client --multiquery
# Iceberg client
export CH_HOST=<server IP> CLICKHOUSE_URL=http://<server IP>:8123
CH_DATABASE=tpcds_ice_sf100 ./chladder.sh 100 iceberg cold,warm,fuzz,lcold
CH_DATABASE=tpcds_ice_sf1000 TIMEOUT=1800 WARM_PASSES=2 FUZZ_SEEDS=11,23 ./chladder.sh 1000 iceberg cold,warm,fuzz,lcold
# driver host
./pull.sh
python3 analyze.py 100; python3 analyze.py 1000; python3 perq.py 100 csv; python3 perq.py 1000 csv
python3 counters.py data/*/counters-*.jsonl
python3 bundle/compare.py res duckdb_nl ch-mt 100    # and ch-mt 1000, ch-ice 100, ch-ice 1000
```

`mt-run.sh` and `ab.sh` are the run's own drivers for the MergeTree box. The Iceberg client's driver was not recovered; the two `chladder.sh` lines follow from the record's protocol, from `chladder.sh` and from the file names `analyze.py` reads. The `launch.sh` role names and the copy steps were not recorded.
