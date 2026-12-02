# Scripts of the 2026-11-29 candidate ladder and many-users runs

Backs [reports/2026-11-29-tpcds-candidate-ladder-many-users.md](../../../reports/2026-11-29-tpcds-candidate-ladder-many-users.md) (REPRODUCE.md entries E2 and E6, Lakeserve rows).

These are the files the run used, recovered from its private archive. Only these substitutions were made: the AWS account ID in bucket names became `${BENCH_BUCKET}`; subnet and security-group IDs, the coordinator IP and internal paths became environment variables; an internal AWS profile, ticket IDs and staff names were removed; tag and resource-name prefixes taken from the ticket ID became `bench-`. No logic was changed.

| File | Runs on | Role |
|---|---|---|
| `cluster.sh` | driver host | launches, grows and terminates the cluster; `publish`/`use` switch builds |
| `client-ud.sh` | client (user data) | Python venv with httpx, duckdb, pyspark-client 4.1.4, pyarrow, pandas |
| `drive.sh`, `drive2.sh`, `drive3.sh` | driver host | successive versions of one driver. `drive.sh` has `rung`, `bi` and `grow`; `drive2.sh` adds `rep`; `drive3.sh` adds `shrink`. The shared steps are identical. |
| `rung.sh` | client | one rung: `s3cold`, `warm`, `fuzz`, `nvmecold`, `warmnoreuse`, with counter scrapes (identical to the main refresh's) |
| `tpcds_bench.py` | client | the harness revision this run used (see below) |
| `conc.py` | client | the many-users driver this run used |
| `compare.py` | client | identical to [harness/compare.py](../../../harness/compare.py) |
| `oracle_check.py` | client | each kept answer against the oracle in either NULL order |
| `planall.py` | client | `EXPLAIN` of every qual statement |
| `test.sh` | build host | `cargo test --locked -j 3 -p lakeserve-distributed` before the run |
| `analyze.py`, `targets.py`, `repan.py`, `cost.py`, `summarize.py`, `conc_an.py` | driver host | summaries, per-statement tables, repeat table, cost, geomeans, many-users analysis |

`tpcds_bench.py` sha256 before the substitutions: `d8940ebed7a1c1c964dbe4ee14779e6aa8179a8135c14948499511779e2f7cc3` (also used by the 2026-11-28 cold-fairness run and the 2026-11-30 main refresh). Its `LS_REUSE_OFF` switch is how `rung.sh`'s `warmnoreuse` step sets `lakeserve.reuse.enabled = false`.

`conc.py` is the version without the DuckDB engine. [harness/conc.py](../../../harness/conc.py) is the later one, used by the DuckDB run, which adds DuckDB; the Lakeserve and ClickHouse code paths are the same in both. [harness/summarize.py](../../../harness/summarize.py) and [harness/conc_an.py](../../../harness/conc_an.py) are later revisions of `summarize.py` and `conc_an.py` that also read the normalized CSVs in `results/`.

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `BENCH_BUCKET` | cluster.sh, drive*.sh | bucket with the Iceberg tables and the binaries (`tmp/bench-lakeserve/bin`) |
| `SUBNET`, `CLUSTER_SG`, `EXTRA_SG` | cluster.sh | subnet; security group shared by the cluster's members; one more group every instance joins |
| `LAKESERVE_RELEASE_ROOT` | cluster.sh | directory with `infra/aws/images/lakeserve/VERSION` and `SHA256SUMS` (read at start; used only without `BINARY_S3`) |
| `COORD_IP` | analyze.py | the coordinator's private IP, to tell its counters from the workers' |
| `PUB_DIR` | analyze.py, targets.py | the published runs compared against, in the layout of the time: `runs/client/lakeserve-sf*-fix1-w*.jsonl`, `runs/client/clickhouse-sf*-m8gd16.jsonl`, `reports/raw/2026-11-28-tpcds-cold-fairness-lakeserve.jsonl` (the same records are now in `results/` and the raw-data release) |
| `BUILD_ROOT` | test.sh | build directory holding `lakeserve/src/lakeserve` (the unpacked sources) |

The driver reads the client's public IP from `client.ip`. This kit has no step that launches and prepares the client: `/opt/bench` on the client holds the files above, `queries/lakeserve`, the unpacked oracle, `nodes.txt` and `ls.env` (`LAKESERVE_URL`, `LAKESERVE_PASSWORD`, `LAKESERVE_BUILD`). The later main-refresh driver scripts this preparation in its `client` and `setup` steps ([../2026-11-30-tpcds-main-refresh/drive.sh](../2026-11-30-tpcds-main-refresh/drive.sh)).

## Run order

```sh
cd scripts/runs/2026-11-29-tpcds-candidate-ladder-many-users
WORKERS=4 BINARY_S3=s3://$BENCH_BUCKET/tmp/bench-lakeserve/bin WORKER_TYPE=m8gd.4xlarge COORD_TYPE=m8gd.xlarge SPOT=1 ./cluster.sh launch
./cluster.sh publish cand lakeserve-cand; ./cluster.sh publish fix1 lakeserve-fix1
S1000='WARM_PASSES=2 FUZZ_SEEDS=11,23 TIMEOUT=1800'
# 4 workers
./drive3.sh "rung:4:1000:cand:cand-w4:s3cold,warm,fuzz,nvmecold,warmnoreuse:$S1000" 'rung:4:100:cand:cand-w4:s3cold,warm,fuzz,nvmecold,warmnoreuse:' \
  bi:4:100:cand:cand-w4:1,16,32,64 bi:4:1000:cand:cand-w4:1,16,32 \
  rep:4:100:q42,q50,q64,q72:qual,11:cand,fix1:2 rep:4:1000:q48,q57:qual,23:cand,fix1:2
# 8 and 16 workers
./drive3.sh grow:8 "rung:8:1000:cand:cand-w8:s3cold,warm,fuzz,nvmecold:$S1000" 'rung:8:100:cand:cand-w8:s3cold,warm,fuzz,nvmecold:'
./drive3.sh grow:16 "rung:16:1000:cand:cand-w16:s3cold,warm,fuzz,nvmecold:$S1000" 'rung:16:100:cand:cand-w16:s3cold,warm,fuzz,nvmecold:' \
  bi:16:100:cand:cand-w16:1,16,32,64 bi:16:1000:cand:cand-w16:1,16,32 rep:16:1000:q24b,q25,q48,q67:qual,11:cand,fix1:2
# back to 8 workers
./drive3.sh shrink:8 rep:8:1000:q48,q76,q89,q92,q98:qual,23:cand,fix1:2
# analysis, with runs/ and metrics/ copied from the client into data/
python3 analyze.py data; python3 targets.py data; python3 cost.py
python3 repan.py data/runs/lakeserve-sf*-rep-w*.jsonl
python3 conc_an.py data/runs/conc-lakeserve-sf100-cand-w4.jsonl REF.jsonl
# on the client: python3 oracle_check.py /opt/bench/results/<config> SF
```

The sequence is the record's ("4 workers … → grow to 8 … → grow to 16 … → shrink to 8 (repeats)"). The exact arguments were not recorded; the ones above follow from the record, the drivers and the config, run, seed and statement names in [results/statements/2026-11-29-tpcds-candidate-ladder.csv](../../../results/statements/2026-11-29-tpcds-candidate-ladder.csv) and [results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv](../../../results/concurrency/2026-11-29-tpcds-candidate-bi-conc.csv). Which of the three driver versions ran each step was not recorded.
