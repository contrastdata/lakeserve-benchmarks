-- Copied unchanged (below this header) from github.com/contrastdata/lakeserve bench/datagen/tpcds.sql at commit
-- 63af502591201596d109c6e289905994156a5e05 (origin/main, 2026-12-02). Which revision the 2026-11 data runs
-- used was not recorded. Run by ice.sh through spark.sh.
-- TPC-DS as Iceberg tables, loaded as generated. Variables: db, src (one directory of Parquet
-- files per table), props (table properties). The tables back the planner's completeness test
-- (all 99 queries), not a comparison.
CREATE NAMESPACE IF NOT EXISTS glue.${db};

DROP TABLE IF EXISTS glue.${db}.call_center PURGE;
DROP TABLE IF EXISTS glue.${db}.catalog_page PURGE;
DROP TABLE IF EXISTS glue.${db}.catalog_returns PURGE;
DROP TABLE IF EXISTS glue.${db}.catalog_sales PURGE;
DROP TABLE IF EXISTS glue.${db}.customer PURGE;
DROP TABLE IF EXISTS glue.${db}.customer_address PURGE;
DROP TABLE IF EXISTS glue.${db}.customer_demographics PURGE;
DROP TABLE IF EXISTS glue.${db}.date_dim PURGE;
DROP TABLE IF EXISTS glue.${db}.household_demographics PURGE;
DROP TABLE IF EXISTS glue.${db}.income_band PURGE;
DROP TABLE IF EXISTS glue.${db}.inventory PURGE;
DROP TABLE IF EXISTS glue.${db}.item PURGE;
DROP TABLE IF EXISTS glue.${db}.promotion PURGE;
DROP TABLE IF EXISTS glue.${db}.reason PURGE;
DROP TABLE IF EXISTS glue.${db}.ship_mode PURGE;
DROP TABLE IF EXISTS glue.${db}.store PURGE;
DROP TABLE IF EXISTS glue.${db}.store_returns PURGE;
DROP TABLE IF EXISTS glue.${db}.store_sales PURGE;
DROP TABLE IF EXISTS glue.${db}.time_dim PURGE;
DROP TABLE IF EXISTS glue.${db}.warehouse PURGE;
DROP TABLE IF EXISTS glue.${db}.web_page PURGE;
DROP TABLE IF EXISTS glue.${db}.web_returns PURGE;
DROP TABLE IF EXISTS glue.${db}.web_sales PURGE;
DROP TABLE IF EXISTS glue.${db}.web_site PURGE;

CREATE TABLE glue.${db}.call_center USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/call_center`;
CREATE TABLE glue.${db}.catalog_page USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/catalog_page`;
CREATE TABLE glue.${db}.catalog_returns USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/catalog_returns`;
CREATE TABLE glue.${db}.catalog_sales USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/catalog_sales`;
CREATE TABLE glue.${db}.customer USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/customer`;
CREATE TABLE glue.${db}.customer_address USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/customer_address`;
CREATE TABLE glue.${db}.customer_demographics USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/customer_demographics`;
CREATE TABLE glue.${db}.date_dim USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/date_dim`;
CREATE TABLE glue.${db}.household_demographics USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/household_demographics`;
CREATE TABLE glue.${db}.income_band USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/income_band`;
CREATE TABLE glue.${db}.inventory USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/inventory`;
CREATE TABLE glue.${db}.item USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/item`;
CREATE TABLE glue.${db}.promotion USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/promotion`;
CREATE TABLE glue.${db}.reason USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/reason`;
CREATE TABLE glue.${db}.ship_mode USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/ship_mode`;
CREATE TABLE glue.${db}.store USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/store`;
CREATE TABLE glue.${db}.store_returns USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/store_returns`;
CREATE TABLE glue.${db}.store_sales USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/store_sales`;
CREATE TABLE glue.${db}.time_dim USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/time_dim`;
CREATE TABLE glue.${db}.warehouse USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/warehouse`;
CREATE TABLE glue.${db}.web_page USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/web_page`;
CREATE TABLE glue.${db}.web_returns USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/web_returns`;
CREATE TABLE glue.${db}.web_sales USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/web_sales`;
CREATE TABLE glue.${db}.web_site USING iceberg TBLPROPERTIES (${props})
AS SELECT * FROM parquet.`${src}/web_site`;
