#!/bin/bash
# EC2 user data, which runs with no environment: replace ACCOUNT in the bucket names below with
# the benchmark account's ID before launching.
set -x
exec > /var/log/lsbuild.log 2>&1
trap 'aws s3 cp /var/log/lsbuild.log s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-build/main13.log; shutdown -h now' EXIT
export HOME=/root DEBIAN_FRONTEND=noninteractive
apt-get update && apt-get install -y build-essential clang lld cmake protobuf-compiler libprotobuf-dev pkg-config unzip curl
curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-aarch64.zip -o /tmp/aws.zip && cd /tmp && unzip -q aws.zip && ./aws/install
dev=$(lsblk -dpno NAME,MODEL | awk '/Instance Storage/ {print $1; exit}')
mkfs.ext4 -q -F $dev && mkdir -p /mnt/b && mount $dev /mnt/b
curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain 1.99.0
source /root/.cargo/env
cd /mnt/b && aws s3 cp s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-src/main13.tar.gz . && tar -xzf main13.tar.gz
cd /mnt/b/lakeserve && cargo build --profile fast-release -p lakeserve --bin lakeserve || exit 1
b=/mnt/b/lakeserve/target/fast-release/lakeserve
aws s3 cp --quiet $b s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-bin/main13/lakeserve
sha256sum $b | cut -c1-64 | aws s3 cp - s3://lakeserve-bench-ACCOUNT-usw2/tmp/sfbench-bin/main13/lakeserve.sha256
echo BUILD-OK
