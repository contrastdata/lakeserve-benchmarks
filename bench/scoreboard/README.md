# The scoreboard

Given a build of Lakeserve's main, the scoreboard starts a dedicated host, measures the build
there against the last release and against the last main that passed, writes a table, and fails
when main lost ground. It ran every night as a workflow of Lakeserve's repository; here it is run
by hand ([Running it](#running-it)). A change is measured on its own hosts and suites; the
scoreboard is the one place where each main meets the same queries, the same files and the same
rules.

## What runs

One `m8gd.2xlarge` (8 cores, 32 GiB, local NVMe; a spot instance when there is one) per run, which
`nightly.py` starts and which terminates itself. On it, `run.py` runs each suite of the `nightly`
plan of `config.json` in two topologies, as `bench/modes` has them: `local`, one process, and
`cluster`, a coordinator with two workers pinned to half the cores each.

| Suite | Queries | Tables |
|---|---|---|
| `small` | the 12 short queries of `bench/modes/small.json` | TPC-H SF1 and SF10 |
| `tpch` | TPC-H's 22 (`bench/tpch`) | SF10 |
| `tpcds` | DataFusion's TPC-DS queries | SF10 |
| `clickbench` | ClickBench's 43 | `hits`, 100M rows |

The tables are local Iceberg tables written once (`seed.py`, by the release `data.writer` names)
and kept in the scoreboard's bucket: every night reads the same files, checked against their list.
A new `data.version` writes new ones.

The arms of a run, each on fresh servers, in an order that rotates by round:

- `main` and `main_b`: the build of main, twice: twice the starts for the binary every check is
  about, and a look at how far one binary differs from itself.
- `release`: the last release.
- `prev`: the last main whose run passed, once there is one.
- with `--anchors`, older releases (`anchors_weekly` names the usual one), shown beside the
  others and not judged.

Result reuse is off in every arm: with it, a repeated query returns its kept rows and its time
says nothing of how it runs. A pass runs the whole suite once, and every execution counts: the
first on a fresh server (with a cold page cache), the second, and those after, which are the
steady-state time the table shows.

## What fails a run

`score.py` has the rules and `config.json` their tolerances. One start of an arm's servers is one
sample: the same binary's time for a suite moves by a percent or two from one start to the next
(several percent for the short queries) and stays there while the servers run, so a suite runs
over several starts per arm, and a difference counts when it is beyond what the starts show.

- a cell (a suite in a topology) whose steady-state time is more than 1.5% above the faster of
  `release` and `prev` (2% for `clickbench`, 6% for `small`), and three standard errors of its
  starts; beyond the tolerance but within the errors, the cell is inconclusive, and so is the run;
- a query more than 10% and 5 ms slower than in `prev`, by three times its spread between starts,
  with every start of main slower than every start of `prev`;
- a query whose second execution on a server takes twice its steady time and 50 ms more;
- a query, steady in the release, a quarter of whose warm executions take one and a half times
  its fastest (and 50 ms more): something in it depends on the run, as when a server takes
  memory back from an operator and it spills;
- a query that fails in main and runs in the reference.

The short queries take 1 to 8 ms each, and the same two binaries differ on them by up to 3 points
from one run to the next on another host, though by under 1 point between the starts of one run:
hence their 6%. A change of 0.1 ms a statement is below that; it shows in a profile, or in the
instructions a statement takes, which the scoreboard does not count yet.

Against the release, queries are counted and the worst named, not judged: the cell is what holds
main to the release. Answers that differ from the reference are reported, not judged:
`bench/verify` is what checks answers.

`prev` moves only on a run of the `nightly` plan that passes and is published (`nightly.py
publish`), so a loss stays a failure until it is fixed or accepted.

## The ledger

`ledger.json` lists the checks known to fail, each with its reason. An entry names
the check (`cell`, `query`, `second_run`, `unsteady` or `error`), the suite, the topology (`local` or
`cluster`), the query unless the check is `cell`, and the reason. A `cell` or `query` entry may give
a `limit`, a fraction above the reference (0.3 is 30%): the gap is known up to it, and a failure
again beyond it.

```json
{"check": "query", "suite": "tpcds", "mode": "cluster", "query": "q91",
 "reason": "the scan's join probe is off by default since #347: +40% here, see its numbers"}
```
 A listed failure is reported as
known and does not fail the run. To accept a trade (a default that helps some cells and costs a
query here), add its entry in the pull request that makes the trade, with the reason; to close a
gap, remove its entry. A listed check that no longer fails is reported, so that entries do not
outlive their gaps.

## Running it

With `aws` credentials that may start the host and use the bucket, and `gh` signed in to an
account that reads Lakeserve's releases, from the root of this repository:

```bash
export SCOREBOARD_AWS='{"bucket": "...", "security_group": "sg-...", "subnets": ["subnet-..."]}'
export GH_REPO=contrastdata/lakeserve
RUN=$(date -u +%Y%m%d-%H%M%S)
python3 bench/scoreboard/nightly.py prepare --run "$RUN" --plan nightly --sha SHA \
  --main PATH/lakeserve-linux-aarch64.tar.gz
python3 bench/scoreboard/nightly.py launch --run "$RUN"
python3 bench/scoreboard/nightly.py wait --run "$RUN"
cp work/input/meta.json work/output/meta.json
python3 bench/scoreboard/score.py work/output --summary work/summary.md --json work/score.json
python3 bench/scoreboard/nightly.py terminate --run "$RUN"
```

- `--main` is the archive of the build to measure, as Lakeserve's `packaging/release.sh` writes
  it for `linux-aarch64`, and `--sha` its commit. This is the measurement for a change of a
  default: its table shows every cell, not the one the change was made for. Without `--main` the
  last release stands in for main: with `--plan smoke`, that tests the scoreboard, not the engine.
- `--anchors v0.1.5` adds older releases as arms.
- `score.py` writes the table to `work/summary.md` and exits with 1 for a run that fails, 3 for
  one that is inconclusive. After a run of the `nightly` plan on main, `nightly.py publish --run
  "$RUN" --score work/score.json` adds its cells to the history and, if it passed, makes the build
  the `prev` of later runs. A run of a branch is not published.
- `terminate` ends the run's hosts whatever happened before it: run it after a step that failed
  too.
- On any ARM64 Linux host with the tables, without `nightly.py`: `run.py --arm main=PATH --arm
  main_b=PATH --arm release=PATH --plan nightly --tpcds-queries DIR --warehouse DIR --out OUT`,
  then `score.py OUT` with a `meta.json` there that names the arms' roles, as `prepare` writes it.

A run's rows and logs are in `work/output` and under `s3://<bucket>/runs/<run>/`;
`history/history.jsonl` in the bucket has one line per cell per published run.

## What it costs, and what it uses

About an hour and three quarters of one host for the `nightly` plan: some 0.20 USD as a spot
instance, 0.80 USD on demand. In AWS
(`us-east-1`, all tagged `Application=lakeserve-scoreboard`): a bucket and the role
`lakeserve-scoreboard-github`, which the workflow assumed and which may start and terminate
instances tagged so and use that bucket; the host's role `lakeserve-scoreboard-host`, which reads
and writes that bucket only;
and a security group without inbound rules. The host reaches nothing else of the account, and
nothing reaches the host.

`SCOREBOARD_AWS` names the bucket, the security group and the subnets for `nightly.py`, as JSON:
`{"bucket": "...", "security_group": "sg-...", "subnets": ["subnet-...", ...]}`. `config.json` has
the rest: the region, the instance type and its image.

## What it does not measure

Tables on object storage and the block cache; more than eight cores; a cluster on separate hosts;
concurrent queries; writes. Those need hosts of their own (`bench/modes`, `bench/reuse`, and the
others here); what the scoreboard holds is that the engine on local data, in both topologies, does
not get slower unnoticed.
