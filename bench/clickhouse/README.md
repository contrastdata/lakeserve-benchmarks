# ClickHouse baseline

ClickHouse 26.10 on the same instance type as Lakeserve, reading the same Iceberg tables.

- `config.xml` → `/etc/clickhouse-server/config.d/`: metadata on EBS, a 200 GiB filesystem cache
  on the instance's NVMe.
- `users.xml` → `/etc/clickhouse-server/users.d/`: filesystem cache on, query cache off, Iceberg
  metadata reused for up to 60 s (`iceberg_metadata_staleness_ms`).
- `python tables.py | clickhouse-client --multiquery` creates the tables the runners query.
