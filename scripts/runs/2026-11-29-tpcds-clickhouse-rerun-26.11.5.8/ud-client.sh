#!/bin/bash
set -eux
export DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y python3-venv
python3 -m venv /opt/venv && /opt/venv/bin/pip -q install httpx
mkdir -p /opt/bench && chown ubuntu:ubuntu /opt/bench
touch /var/tmp/ready
