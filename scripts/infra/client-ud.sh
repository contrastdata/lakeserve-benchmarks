#!/bin/bash
# User data for a bench client. The pins are those of harness/requirements.txt (see there for which ones a record names).
set -eux
export DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y python3-venv
python3 -m venv /opt/venv && /opt/venv/bin/pip -q install httpx==0.28.1 duckdb==2.0.1 "pyspark-client==4.1.4" pyarrow==21.0.0 pandas==2.3.3 databricks-sql-connector==4.10.0 databricks-sdk==0.171.0
mkdir -p /opt/bench && chown ubuntu:ubuntu /opt/bench
touch /var/tmp/ready
