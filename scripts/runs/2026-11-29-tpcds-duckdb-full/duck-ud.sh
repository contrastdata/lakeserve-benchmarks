#!/bin/bash
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
devs=$(lsblk -dpno NAME,MODEL | awk '/Instance Storage/ {print $1}')
n=$(echo "$devs" | wc -l)
apt-get update && apt-get install -y mdadm python3-venv python3-pip sysstat htop zstd
if [ "$n" -gt 1 ]; then mdadm --create /dev/md0 --level=0 --raid-devices=$n $devs --run; dev=/dev/md0; else dev=$devs; fi
mkfs.ext4 -F -q -E nodiscard $dev && mkdir -p /mnt/nvme && mount -o noatime $dev /mnt/nvme && chown ubuntu:ubuntu /mnt/nvme
snap install aws-cli --classic || true
sudo -u ubuntu python3 -m venv /mnt/nvme/venv
sudo -u ubuntu /mnt/nvme/venv/bin/pip install -q duckdb==2.0.1 httpx
mkdir -p /mnt/nvme/duck-tmp /mnt/nvme/db /opt/bench && chown -R ubuntu:ubuntu /mnt/nvme /opt/bench
touch /var/tmp/ready
