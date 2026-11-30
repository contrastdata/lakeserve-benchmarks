-- SunnyData's transaction benchmark (github.com/hubert-dudek/medium, topics/202607/
-- databricks_transaction_benchmark_bundle), written as the well-kept Iceberg copy.
-- Variables: db, rows, files, cluster (transaction_date or transaction_id).
-- Generation is SunnyData's SQL. Instead of CLUSTER BY + OPTIMIZE FULL, rows are range-partitioned
-- on the clustering key into exactly the file count SunnyData's table ended with, and sorted
-- within each file: the layout a full liquid-clustering rewrite leaves behind.
CREATE NAMESPACE IF NOT EXISTS glue.${db};

DROP TABLE IF EXISTS glue.${db}.customers PURGE;
CREATE TABLE glue.${db}.customers
USING iceberg
TBLPROPERTIES (
  'format-version' = '2',
  'write.parquet.compression-codec' = 'zstd',
  'write.metadata.delete-after-commit.enabled' = 'true',
  'write.metadata.previous-versions-max' = '1'
)
AS SELECT /*+ COALESCE(1) */
  CAST(id + 1 AS INT) AS customer_id,
  CONCAT('Customer ', LPAD(CAST(id + 1 AS STRING), 3, '0')) AS customer_name
FROM range(0, 100, 1, 1);

DROP TABLE IF EXISTS glue.${db}.transactions PURGE;
CREATE TABLE glue.${db}.transactions
USING iceberg
TBLPROPERTIES (
  'format-version' = '2',
  'write.parquet.compression-codec' = 'zstd',
  'write.metadata.delete-after-commit.enabled' = 'true',
  'write.metadata.previous-versions-max' = '1',
  'write.target-file-size-bytes' = '4294967296',
  'write.distribution-mode' = 'none',
  'write.parquet.page-size-bytes' = '${page_bytes}',
  'write.parquet.page-row-limit' = '${page_rows}'
)
AS SELECT /*+ REPARTITION_BY_RANGE(${files}, ${cluster}) */
  CAST(id + 1 AS BIGINT) AS transaction_id,
  CAST(PMOD(id, 100) + 1 AS INT) AS customer_id,
  DATE_ADD(DATE '2020-01-01', CAST(PMOD(id, 1827) AS INT)) AS transaction_date,
  CAST((PMOD(id * 37 + PMOD(id, 100) * 101, 100000) + 100) / 100.0 AS DECIMAL(18, 2)) AS amount
FROM range(0, ${rows}, 1, 1024)
SORT BY ${cluster};

ALTER TABLE glue.${db}.transactions WRITE ORDERED BY ${cluster};
