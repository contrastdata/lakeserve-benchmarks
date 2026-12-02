#!/bin/bash
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
CHV=26.11.5.8
devs=$(lsblk -dpno NAME,MODEL | awk '/Instance Storage/ {print $1}')
n=$(echo "$devs" | wc -l)
apt-get update && apt-get install -y mdadm apt-transport-https ca-certificates curl gnupg
if [ "$n" -gt 1 ]; then mdadm --create /dev/md0 --level=0 --raid-devices=$n $devs --run; dev=/dev/md0; else dev=$devs; fi
curl -fsSL 'https://packages.clickhouse.com/rpm/lts/repodata/repomd.xml.key' | gpg --dearmor -o /usr/share/keyrings/clickhouse-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/clickhouse-keyring.gpg] https://packages.clickhouse.com/deb stable main" > /etc/apt/sources.list.d/clickhouse.list
mkfs.ext4 -F -q -E nodiscard $dev && mkdir -p /mnt/nvme && mount -o noatime $dev /mnt/nvme
apt-get update && apt-get install -y clickhouse-common-static=$CHV clickhouse-server=$CHV clickhouse-client=$CHV
mkdir -p /mnt/nvme/clickhouse/tmp /mnt/nvme/clickhouse-cache && chown -R clickhouse:clickhouse /mnt/nvme/clickhouse /mnt/nvme/clickhouse-cache
cat > /etc/clickhouse-server/config.d/bench.xml <<'X'
<clickhouse>
  <listen_host>0.0.0.0</listen_host>
  <tmp_path>/mnt/nvme/clickhouse/tmp/</tmp_path>
  <filesystem_caches><s3_cache><path>/mnt/nvme/clickhouse-cache/</path><max_size>2000Gi</max_size></s3_cache></filesystem_caches>
</clickhouse>
X
tok=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')
mac=$(curl -fsS -H "X-aws-ec2-metadata-token: $tok" http://169.254.169.254/latest/meta-data/mac)
vpc_cidr=$(curl -fsS -H "X-aws-ec2-metadata-token: $tok" http://169.254.169.254/latest/meta-data/network/interfaces/macs/$mac/vpc-ipv4-cidr-block)
cat > /etc/clickhouse-server/users.d/bench.xml <<X
<clickhouse><profiles><default>
  <max_memory_usage>0</max_memory_usage><use_query_cache>0</use_query_cache>
  <filesystem_cache_name>s3_cache</filesystem_cache_name><enable_filesystem_cache>1</enable_filesystem_cache>
  <s3_allow_server_credentials_in_user_queries>1</s3_allow_server_credentials_in_user_queries><iceberg_metadata_staleness_ms>60000</iceberg_metadata_staleness_ms>
</default></profiles>
<users><default><networks><ip>$vpc_cidr</ip><ip>127.0.0.1</ip></networks></default></users></clickhouse>
X
systemctl enable --now clickhouse-server
snap install aws-cli --classic || true
touch /var/tmp/ready
