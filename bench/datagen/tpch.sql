-- TPC-H as the well-kept Iceberg copy. Variables: db, src (directory of tpchgen-cli Parquet output).
-- Tables are loaded as generated, then lineitem and orders are rewritten in full, sorted on the
-- column Q6 and the date-range queries prune on, at about 256 MB per file (Databricks' size for
-- tables under 2.56 TB). One file group covers the whole table so the sort is global.
CREATE NAMESPACE IF NOT EXISTS glue.${db};

DROP TABLE IF EXISTS glue.${db}.region PURGE;
DROP TABLE IF EXISTS glue.${db}.nation PURGE;
DROP TABLE IF EXISTS glue.${db}.supplier PURGE;
DROP TABLE IF EXISTS glue.${db}.customer PURGE;
DROP TABLE IF EXISTS glue.${db}.part PURGE;
DROP TABLE IF EXISTS glue.${db}.partsupp PURGE;
DROP TABLE IF EXISTS glue.${db}.orders PURGE;
DROP TABLE IF EXISTS glue.${db}.lineitem PURGE;

CREATE TABLE glue.${db}.region USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/region`;
CREATE TABLE glue.${db}.nation USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/nation`;
CREATE TABLE glue.${db}.supplier USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/supplier`;
CREATE TABLE glue.${db}.customer USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/customer`;
CREATE TABLE glue.${db}.part USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/part`;
CREATE TABLE glue.${db}.partsupp USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/partsupp`;
CREATE TABLE glue.${db}.orders USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/orders`;
CREATE TABLE glue.${db}.lineitem USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/lineitem`;

ALTER TABLE glue.${db}.lineitem WRITE ORDERED BY l_shipdate;
ALTER TABLE glue.${db}.orders WRITE ORDERED BY o_orderdate;
CALL glue.system.rewrite_data_files(table => 'glue.${db}.lineitem', strategy => 'sort',
  sort_order => 'l_shipdate ASC NULLS LAST',
  options => map('rewrite-all', 'true', 'target-file-size-bytes', '268435456',
                 'max-file-group-size-bytes', '10995116277760'));
CALL glue.system.rewrite_data_files(table => 'glue.${db}.orders', strategy => 'sort',
  sort_order => 'o_orderdate ASC NULLS LAST',
  options => map('rewrite-all', 'true', 'target-file-size-bytes', '268435456',
                 'max-file-group-size-bytes', '10995116277760'));
