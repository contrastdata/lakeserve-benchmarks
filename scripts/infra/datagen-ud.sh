#!/bin/bash
# User data for the datagen host (gen.sh, ice.sh). DuckDB is pinned to 2.0.1, the version of the oracle and the
# DuckDB runs; the version that converted the published Parquet was not recorded. pyarrow's version was not recorded
# either; 21.0.0 is a pin chosen for reruns.
set -eux
dev=$(lsblk -dn -o NAME,MODEL | awk '/Instance Storage/ {print "/dev/"$1; exit}')
mkfs.ext4 -F -q -E nodiscard "$dev" && mkdir -p /mnt/nvme && mount -o noatime "$dev" /mnt/nvme && chown ubuntu:ubuntu /mnt/nvme
apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q build-essential git flex bison byacc python3-venv python3-pip openjdk-17-jre-headless unzip pigz htop
snap install aws-cli --classic
sudo -u ubuntu python3 -m venv /mnt/nvme/venv && sudo -u ubuntu /mnt/nvme/venv/bin/pip install -q duckdb==2.0.1 pyarrow==21.0.0
touch /mnt/nvme/.ready
