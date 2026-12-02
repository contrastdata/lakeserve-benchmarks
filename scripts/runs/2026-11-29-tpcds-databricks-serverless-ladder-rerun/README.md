# Scripts of the 2026-11-29 Databricks SQL Serverless rerun

Backs [reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md](../../../reports/2026-11-29-tpcds-databricks-serverless-ladder-rerun.md) (REPRODUCE.md entry E4).

These are the files the run used, recovered from its private archive. Only these substitutions were made: the Databricks workspace hostname, the service principal's client ID and the warehouse IDs became environment variables; internal paths became environment variables or the script's own directory; the workspace ID was removed from a comment. No logic was changed.

`bench/` is what ran on the us-east-2 client in `/opt/bench`; the other files ran on the driver host or as user data.

| File | Runs on | Role |
|---|---|---|
| `client-ud.sh` | client (user data) | venv with databricks-sql-connector 4.10.0 and databricks-sdk (0.171.0 per the record), no pyarrow |
| `bench/run-size.sh` | client | one warehouse: SF100 ladder, SF1000 ladder, stop |
| `bench/dbx-ladder.sh` | client | the ladder for one warehouse: cold (stop, wait, start), warm, fuzz. Same protocol as [scripts/databricks/dbx-ladder.sh](../../databricks/dbx-ladder.sh), plus log lines and a client-side path |
| `bench/dbxp.sh` | client | REST call with an OAuth M2M token |
| `bench/tpcds_bench.py` | client | the harness revision this run used (see below) |
| `stopwatch.sh` | driver host | keeps stopping the Medium and Large warehouses once their run ends (a stop sent right after the last statement was ignored twice) |
| `dbx_hist.py` | driver host | query history with metrics for one warehouse and time window; identical to [scripts/databricks/dbx_hist.py](../../databricks/dbx_hist.py) |
| `ana.py` | driver host | new run against the first sample: server-side time, client time, cache and bytes read; writes `summary.csv` and `deltas.csv` |
| `dbx_an.py`, `dbx_srv.py`, `dbx_c94.py` | driver host | summary and answer check against the oracle, server-side times per statement, 94-statement geomeans. `dbx_srv.py` and `dbx_c94.py` are identical to the files in [scripts/databricks/](../../databricks/); `dbx_an.py` differs from that copy only in reading kept answers from `results/` instead of `answers/` |
| `compare.py` | driver host | identical to [harness/compare.py](../../../harness/compare.py) |

`bench/tpcds_bench.py` sha256 before the substitutions: `f1eb36f169cb06c49fce1cd96874e54f9bb8ee62c0eb9ee731d3b365e5e14306`, the same file as the 2026-11-29 ClickHouse rerun's (its record cites `f1eb36f1…14306`).

## Environment

| Variable | Used by | Meaning |
|---|---|---|
| `DATABRICKS_SERVER_HOSTNAME` | dbx-ladder.sh, dbxp.sh | the workspace host |
| `DATABRICKS_CLIENT_ID` | dbx-ladder.sh, dbxp.sh | the service principal; its secret is read from `.dbxp-secret` beside the script |
| `WH_M`, `WH_L` | stopwatch.sh | the Medium and Large warehouse IDs |
| `RERUN_DIR` | stopwatch.sh, dbx_hist.py, ana.py | the driver host's working directory: `dbxp.sh` (the [scripts/databricks/](../../databricks/dbxp.sh) one), `.dbxp-secret`, and the first sample's `runs-dbx/databricks-sf*-*.csv` |

The warehouses and the catalog were created by hand. [scripts/databricks/dbx-setup.sh](../../databricks/dbx-setup.sh) creates them with the recorded settings, and [scripts/databricks/dbx-load.sh](../../databricks/dbx-load.sh) loads the tables (they were built on 2026-11-27 and not changed for this run).

## Run order

```sh
# client (m8g.large, us-east-2a, client-ud.sh as user data): bench/* and queries/databricks in /opt/bench, plus .dbxp-secret
cd /opt/bench && mkdir -p logs
for s in M:$WH_M L:$WH_L XL:$WH_XL; do nohup ./run-size.sh ${s%%:*} ${s#*:} > logs/${s%%:*}.log 2>&1 & done
# driver host, with client.ip beside stopwatch.sh
./stopwatch.sh
# after the run, per size and scale factor: query history for the run's time window, then the analysis
python3 dbx_hist.py WAREHOUSE_ID START_EPOCH END_EPOCH runs-dbx/history-sfSF-SIZE.jsonl
python3 ana.py
python3 dbx_an.py 100 M L XL; python3 dbx_an.py 1000 M L XL
```

`run-size.sh` and `stopwatch.sh` are the run's own drivers. The record says the three warehouses ran at the same time, each SF100 then SF1000 then a stop; the loop above starts them that way. The exact launch lines, the time windows passed to `dbx_hist.py` and the copy of `runs-dbx/` from the client to the driver host were not recorded.
