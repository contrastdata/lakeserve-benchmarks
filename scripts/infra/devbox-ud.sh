#!/bin/bash
# EC2 user data, which runs with no environment: replace ACCOUNT in the bucket names below with
# the benchmark account's ID before launching.
set -x
exec > /var/log/devbox.log 2>&1
export HOME=/root DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y build-essential clang lld cmake protobuf-compiler libprotobuf-dev pkg-config unzip curl rsync
dev=$(lsblk -dpno NAME,MODEL | awk '/Instance Storage/ {print $1; exit}')
mkfs.ext4 -q -F $dev && mkdir -p /mnt/b && mount -o noatime $dev /mnt/b && chown ubuntu:ubuntu /mnt/b
sudo -u ubuntu bash -lc 'curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain 1.99.0 -c clippy,rustfmt'
sudo -u ubuntu bash -lc 'cd /mnt/b && snap run aws s3 cp s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-src/main13.tar.gz . 2>/dev/null || true'
snap install aws-cli --classic
sudo -u ubuntu bash -lc 'cd /mnt/b && /snap/bin/aws s3 cp --quiet s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-src/main13.tar.gz . && tar -xzf main13.tar.gz && cd lakeserve && source ~/.cargo/env && CARGO_TARGET_DIR=/mnt/b/target cargo test -p lakeserve-distributed --no-run 2>&1 | tail -3'
touch /var/tmp/ready
