#!/bin/bash
set -eux
export DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y python3-venv
python3 -m venv /opt/venv && /opt/venv/bin/pip -q install httpx duckdb "pyspark-client==4.1.4" pyarrow pandas
mkdir -p /opt/bench && chown ubuntu:ubuntu /opt/bench
touch /var/tmp/ready
