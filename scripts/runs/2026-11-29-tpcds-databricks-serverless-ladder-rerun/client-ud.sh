#!/bin/bash
set -eux
export DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y python3-venv chrony
python3 -m venv /opt/venv && /opt/venv/bin/pip -q install databricks-sql-connector==4.10.0 databricks-sdk
mkdir -p /opt/bench && chown ubuntu:ubuntu /opt/bench
touch /var/tmp/ready
