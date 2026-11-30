# The nightly scoreboard

Every night at 09:00 UTC the `Scoreboard` workflow of this repository builds Lakeserve's main,
starts a dedicated host, measures main there against the last release and against the last main
that passed, publishes a table, and fails when main lost ground. A change is measured on its own hosts and suites; the scoreboard is
the one place where every night's main meets the same queries, the same files and the same rules.

## What runs

One `m8gd.2xlarge` (8 cores, 32 GiB, local NVMe; a spot instance when there is one) per run, which
the workflow starts and which terminates itself. On it, `run.py` runs each suite of the `nightly`
plan of `config.json` in two topologies, as `bench/modes` has them: `local`, one process, and
`cluster`, a coordinator with two workers pinned to half the cores each.

| Suite | Queries | Tables |
|---|---|---|
| `small` | the 12 short queries of `bench/modes/small.json` | TPC-H SF1 and SF10 |
| `tpch` | TPC-H's 22 (`bench/c2`) | SF10 |
| `tpcds` | DataFusion's TPC-DS queries | SF10 |
| `clickbench` | ClickBench's 43 | `hits`, 100M rows |

The tables are local Iceberg tables written once (`seed.py`, by the release `data.writer` names)
and kept in the scoreboard's bucket: every night reads the same files, checked against their list.
A new `data.version` writes new ones.

The arms of a run, each on fresh servers, in an order that rotates by round:

- `main` and `main_b`: tonight's main, twice: twice the starts for the binary every check is
  about, and a look at how far one binary differs from itself.
- `release`: the last release.
- `prev`: the last main whose run passed, once there is one.
- on Sundays, the older releases of `anchors_weekly`, shown beside the others and not judged.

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
  `release` and `prev` (2% for `clickbench`, 3% for `small`), and three standard errors of its
  starts; beyond the tolerance but within the errors, the cell is inconclusive, and so is the run;
- a query more than 10% and 5 ms slower than in `prev`, by three times its spread between starts,
  with every start of main slower than every start of `prev`;
- a query whose second execution on a server takes twice its steady time and 50 ms more;
- a query that fails in main and runs in the reference.

Against the release, queries are counted and the worst named, not judged: the cell is what holds
main to the release. Answers that differ from the reference are reported, not judged:
`bench/verify` is what checks answers.

A run that fails opens the issue labelled `scoreboard`, or adds to the open one; the next run that
passes closes it. `prev` moves only on a run that passes, so a loss stays a failure until it is
fixed or accepted.

## The ledger

`ledger.json` lists the checks known to fail, each with its reason. An entry names
the check (`cell`, `query`, `second_run` or `error`), the suite, the topology (`local` or
`cluster`), the query unless the check is `cell`, and the reason. A `cell` entry may give a
`limit`: the gap is known up to it, and a failure again beyond it.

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

- A branch of Lakeserve, before it merges: `gh workflow run scoreboard.yml -R
  contrastdata/lakeserve-benchmarks -f lakeserve_ref=BRANCH` builds the branch and measures it in
  main's place, against the last release and the last main that passed, on a host
  of its own; nothing is recorded. This is the measurement for a change of a default: its table
  shows every cell, not the one the change was made for. `-f plan=smoke` runs the short plan,
  `-f anchors=v0.1.5` adds older releases.
- A pull request that changes `bench/scoreboard` or the workflow runs the `smoke` plan with the
  last release standing in for main: it tests the scoreboard, not the engine.
- On any ARM64 Linux host with the tables: `run.py --arm main=PATH --arm main_b=PATH --arm
  release=PATH --plan nightly --tpcds-queries DIR --warehouse DIR --out OUT`, then `score.py OUT`
  with a `meta.json` there that names the arms' roles (the workflow's `Score` step writes one).

Each run's table is in its workflow summary; its rows, logs and summary are the run's artifact
and `s3://<bucket>/runs/<run>/`; `history/history.jsonl` there has one line per cell per night.

## What it costs, and what it uses

About an hour and three quarters of one host a night: some 0.20 USD as a spot instance, 0.80 USD
on demand. In AWS
(`us-east-1`, all tagged `Application=lakeserve-scoreboard`): a bucket and a role, which GitHub
Actions of this repository assumes and which may start and terminate instances tagged so and use
that bucket; the host's role `lakeserve-scoreboard-host`, which reads and writes that bucket only;
and a security group without inbound rules. The host reaches nothing else of the account, and
nothing reaches the host.

The repository variable `LAKESERVE_SCOREBOARD_AWS` names those for the workflow, as JSON:
`{"role": "arn:aws:iam::ACCOUNT:role/...", "bucket": "...", "security_group": "sg-...", "subnets":
["subnet-...", ...]}`. `config.json` has the rest: the region, the instance type and its image.

## What it does not measure

Tables on object storage and the block cache; more than eight cores; a cluster on separate hosts;
concurrent queries; writes. Those need hosts of their own (`bench/modes`, `bench/reuse`, and the
others here); what the scoreboard holds is that the engine on local data, in both topologies, does
not get slower unnoticed.
