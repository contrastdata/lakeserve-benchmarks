#!/bin/bash
set -eux
dev=$(lsblk -dn -o NAME,MODEL | awk '/Instance Storage/ {print "/dev/"$1; exit}')
mkfs.ext4 -F -q -E nodiscard "$dev" && mkdir -p /mnt/nvme && mount -o noatime "$dev" /mnt/nvme && chown ubuntu:ubuntu /mnt/nvme
apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q build-essential git flex bison byacc python3-venv python3-pip openjdk-17-jre-headless unzip pigz htop
snap install aws-cli --classic
sudo -u ubuntu python3 -m venv /mnt/nvme/venv && sudo -u ubuntu /mnt/nvme/venv/bin/pip install -q duckdb pyarrow
touch /mnt/nvme/.ready
