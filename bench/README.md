# Lakeserve's own benchmarks and checks

The scripts that measure [Lakeserve](https://github.com/contrastdata/lakeserve), and the engines
it is compared with, on the same tables. They were `bench/` in Lakeserve's repository. Each
directory's README or its scripts' headers say what it measures and how to run it;
`workloads.py` holds the queries several of them share. [verify](verify) holds the suites that
compare Lakeserve's answers with Spark's, which the nightly checks run
([ci/nightly.sh](../ci/nightly.sh)), and [scoreboard](scoreboard) the comparison of a build of
main with the last release on a dedicated host.

The scripts that read Lakeserve's source (its gold data, the TPC-DS queries of its DataFusion
fork) expect Lakeserve and the forks checked out beside this repository:
`lakeserve/`, `datafusion/` and `arrow-rs/` next to `lakeserve-benchmarks/`.

The scripts that read tables from a catalog expect the AWS Glue Data Catalog of the account whose
credentials they run with, and its bucket `lakeserve-bench-ACCOUNT-usw2`
(`ci/glue-catalog.env`); `WAREHOUSE` or `BUCKET` names another.

## Workloads from other projects

- **TPC-H and TPC-DS.** The queries in [c2/queries](c2/queries) are Apache DataFusion's TPC-H
  benchmark queries, and the TPC-DS queries are read from the DataFusion fork checked out beside
  this repository. The tables are generated with tpchgen-cli and DuckDB's `dbgen` and `dsdgen`.
  These workloads are derived from the TPC-H and TPC-DS benchmarks. Their results are not audited
  and are not comparable to published TPC-H or TPC-DS results. TPC-H and TPC-DS are trademarks of
  the Transaction Processing Performance Council.
- **ClickBench.** [ClickBench](https://github.com/ClickHouse/ClickBench) is licensed under
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), so its queries are not in
  this repository. `workloads.clickbench()` reads them from the file `CLICKBENCH_QUERIES` names,
  or fetches them once from a fixed commit of ClickBench and keeps them in the user's cache
  directory. The `hits` table is ClickBench's dataset.
- **S1.** The four queries of `S1` in `workloads.py` are those of SunnyData's transaction
  benchmark, run by its procedure ([s1](s1)).
- **Join Order Benchmark.** [history](history) can run it; its queries are not in this repository.
