#!/bin/bash
# setup.sh ROLE [ARGS]: prepares one benchmark machine (Ubuntu 24.04 on AWS Graviton, m8gd), as root. Copy it and
# scripts/config.env to the machine and run it there:
#   scp scripts/setup.sh scripts/config.env ubuntu@HOST: && ssh ubuntu@HOST 'sudo bash setup.sh ROLE [ARGS]'
#
# Roles:
#   lakeserve-standalone              Lakeserve as one database on one machine (`lakeserve start`); a query may use
#                                     all of the memory (memory.query_fraction = 1)
#   lakeserve-coordinator             the coordinator of a Lakeserve cluster
#   lakeserve-worker COORDINATOR_IP   a worker of that coordinator
#   clickhouse                        ClickHouse: MergeTree on NVMe, an NVMe cache for S3 reads (CH_CACHE, default
#                                     2000Gi), Iceberg metadata reused for 60 s, query result cache off. On a cluster,
#                                     CLUSTER_HOSTS (the nodes' private IPs) makes one shard of those replicas named
#                                     `bench`, and KEEPER_HOSTS (3 of them) runs ClickHouse Keeper there for
#                                     ReplicatedMergeTree
#   duckdb                            DuckDB DUCKDB_VERSION (2.0.1) for Python, on the machine it benchmarks
#   client                            Python with the clients tpcds_bench.py uses
#   nvme                              only the instance-store disks at /mnt/nvme, which every role mounts first
# LS_TARBALL, the path of a Lakeserve archive (lakeserve-linux-aarch64.tar.gz) on this machine, installs that build
# instead of release LS_VERSION: the nightly run (nightly/) measures Lakeserve's main this way.
# Every Lakeserve machine reads the Iceberg tables through the AWS Glue catalog of AWS_ACCOUNT_ID, with the machine's
# instance role (S3 and Glue read access).
set -euo pipefail
ROLE=$1
[ -f ./config.env ] && . ./config.env
LS_VERSION=${LS_VERSION:-0.1.10}
LS_SHA256=${LS_SHA256:-85fc323b3f764b5804f9304caa652123f5a5e79cc4289dbcbd8a0615a9969e94}
CH_VERSION=${CH_VERSION:-26.11.5.8}
DUCKDB_VERSION=${DUCKDB_VERSION:-2.0.1}
REGION=${REGION:-us-west-2}
export DEBIAN_FRONTEND=noninteractive

# Every instance-store disk, striped, at /mnt/nvme.
if ! mountpoint -q /mnt/nvme; then
  apt-get update -q && apt-get install -y -q mdadm
  devs=$(lsblk -dpno NAME,MODEL | awk '/Instance Storage/ {print $1}')
  n=$(echo "$devs" | wc -l)
  if [ "$n" -gt 1 ]; then mdadm --create /dev/md0 --level=0 --raid-devices="$n" $devs --run; dev=/dev/md0; else dev=$devs; fi
  mkfs.ext4 -F -q -E nodiscard "$dev" && mkdir -p /mnt/nvme && mount -o noatime "$dev" /mnt/nvme
fi
sysctl -q -w vm.dirty_ratio=80 vm.dirty_background_ratio=5

case "$ROLE" in
lakeserve-standalone|lakeserve-coordinator|lakeserve-worker)
  id lakeserve >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin lakeserve
  mkdir -p /mnt/nvme/cache /mnt/nvme/ls /etc/lakeserve
  tmp=$(mktemp -d)
  if [ -n "${LS_TARBALL:-}" ]; then
    cp "$LS_TARBALL" "$tmp/ls.tgz"
  else
    curl -fsSL "https://lakeserve.contrastdb.com/$LS_VERSION/lakeserve-linux-aarch64.tar.gz" -o "$tmp/ls.tgz"
    echo "$LS_SHA256  $tmp/ls.tgz" | sha256sum --check --strict -
  fi
  tar -xzf "$tmp/ls.tgz" -C "$tmp" && install -m 755 "$(find "$tmp" -name lakeserve -type f | head -1)" /usr/local/bin/lakeserve
  rm -rf "$tmp"
  umask 077
  printf '%s' "$MESH_SECRET" > /etc/lakeserve/mesh-secret
  rm -f /etc/lakeserve/password
  LAKESERVE_PASSWORD="$LS_PASSWORD" /usr/local/bin/lakeserve password --file /etc/lakeserve/password
  volume=$(df -P -B1 /mnt/nvme | awk 'NR == 2 {print $2}')
  cat > /etc/lakeserve/env <<ENV
LAKESERVE_CATALOG__LIST='[{name="glue",type="glue",region="$REGION",catalog_id="$AWS_ACCOUNT_ID",warehouse="s3://$BUCKET/iceberg"}]'
LAKESERVE_CATALOG__DEFAULT_CATALOG=glue
LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache
LAKESERVE_BLOCK_CACHE__DISK__SIZE=$(( volume * 60 / 100 ))
LAKESERVE_MEMORY__FRACTION=0.85
LAKESERVE_SESSION__LAKESERVE__REUSE__ENABLED=false
TMPDIR=/mnt/nvme
AWS_REGION=$REGION
RUST_LOG=info
ENV
  # (tpcds_bench.py turns reuse on for its own session: join builds and planned file lists, not complete results.)
  token=$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')
  ip=$(curl -fsS -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/local-ipv4)
  case "$ROLE" in
  lakeserve-standalone)
    echo "LAKESERVE_MEMORY__QUERY_FRACTION=1" >> /etc/lakeserve/env
    echo "LAKESERVE_PASSWORD=$LS_PASSWORD" >> /etc/lakeserve/env
    exec_line="/usr/local/bin/lakeserve start --data-dir /mnt/nvme/ls --address 0.0.0.0:15002 --http-address 0.0.0.0:15080 --http-allowed-host *";;
  lakeserve-coordinator)
    exec_line="/usr/local/bin/lakeserve coordinator --address 0.0.0.0:15002 --http-address 0.0.0.0:15080 --metrics-address 0.0.0.0:9464 --mesh-address 0.0.0.0:15010 --mesh-secret-file /etc/lakeserve/mesh-secret --password-file /etc/lakeserve/password";;
  lakeserve-worker)
    exec_line="/usr/local/bin/lakeserve worker --coordinator $2:15010 --mesh-secret-file /etc/lakeserve/mesh-secret --id $(hostname) --mesh-address $ip:15011 --metrics-address 0.0.0.0:9464";;
  esac
  chown -R lakeserve:lakeserve /etc/lakeserve /mnt/nvme
  cat > /etc/systemd/system/lakeserve.service <<UNIT
[Unit]
After=network-online.target
[Service]
User=lakeserve
EnvironmentFile=/etc/lakeserve/env
WorkingDirectory=/mnt/nvme
ExecStart=$exec_line
Restart=always
LimitNOFILE=1048576
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload && systemctl enable --now lakeserve
  /usr/local/bin/lakeserve --version
  ;;
clickhouse)
  apt-get install -y -q apt-transport-https ca-certificates curl gnupg python3
  curl -fsSL 'https://packages.clickhouse.com/rpm/lts/repodata/repomd.xml.key' | gpg --dearmor --yes -o /usr/share/keyrings/clickhouse-keyring.gpg
  echo "deb [signed-by=/usr/share/keyrings/clickhouse-keyring.gpg] https://packages.clickhouse.com/deb stable main" > /etc/apt/sources.list.d/clickhouse.list
  apt-get update -q
  apt-get install -y -q "clickhouse-server=$CH_VERSION" "clickhouse-client=$CH_VERSION" "clickhouse-common-static=$CH_VERSION"
  mkdir -p /mnt/nvme/clickhouse/tmp /mnt/nvme/clickhouse-cache
  chown -R clickhouse:clickhouse /mnt/nvme/clickhouse /mnt/nvme/clickhouse-cache
  cat > /etc/clickhouse-server/config.d/bench.xml <<X
<clickhouse>
  <listen_host>0.0.0.0</listen_host>
  <path>/mnt/nvme/clickhouse/</path>
  <tmp_path>/mnt/nvme/clickhouse/tmp/</tmp_path>
  <filesystem_caches><s3_cache><path>/mnt/nvme/clickhouse-cache/</path><max_size>${CH_CACHE:-2000Gi}</max_size></s3_cache></filesystem_caches>
  <max_table_size_to_drop>0</max_table_size_to_drop>
</clickhouse>
X
  cat > /etc/clickhouse-server/users.d/bench.xml <<X
<clickhouse><profiles><default>
  <max_memory_usage>0</max_memory_usage><use_query_cache>0</use_query_cache>
  <filesystem_cache_name>s3_cache</filesystem_cache_name><enable_filesystem_cache>1</enable_filesystem_cache>
  <s3_allow_server_credentials_in_user_queries>1</s3_allow_server_credentials_in_user_queries><iceberg_metadata_staleness_ms>60000</iceberg_metadata_staleness_ms>
</default></profiles>
<users><default><networks><ip>${VPC_CIDR:-172.31.0.0/16}</ip><ip>127.0.0.1</ip></networks></default></users></clickhouse>
X
  if [ -n "${CLUSTER_HOSTS:-}" ]; then
    { echo '<clickhouse><remote_servers><bench><shard>'
      for h in $CLUSTER_HOSTS; do echo "<replica><host>$h</host><port>9000</port></replica>"; done
      echo '</shard></bench></remote_servers></clickhouse>'; } > /etc/clickhouse-server/config.d/cluster.xml
  fi
  if [ -n "${KEEPER_HOSTS:-}" ]; then
    me=$(hostname -I | awk '{print $1}'); i=0; raft=""; zk=""; my_id=""
    for h in $KEEPER_HOSTS; do i=$((i + 1)); [ "$h" = "$me" ] && my_id=$i
      raft+="<server><id>$i</id><hostname>$h</hostname><port>9234</port></server>"
      zk+="<node><host>$h</host><port>9181</port></node>"; done
    mkdir -p /mnt/nvme/keeper && chown clickhouse:clickhouse /mnt/nvme/keeper
    { echo "<clickhouse><macros><shard>1</shard><replica>$me</replica></macros><zookeeper>$zk</zookeeper>"
      [ -n "$my_id" ] && echo "<keeper_server><tcp_port>9181</tcp_port><server_id>$my_id</server_id>
        <log_storage_path>/mnt/nvme/keeper/log</log_storage_path><snapshot_storage_path>/mnt/nvme/keeper/snapshots</snapshot_storage_path>
        <raft_configuration>$raft</raft_configuration></keeper_server>"
      echo "</clickhouse>"; } > /etc/clickhouse-server/config.d/keeper.xml
  fi
  systemctl enable clickhouse-server && systemctl restart clickhouse-server
  for _ in $(seq 1 60); do clickhouse-client -q 'SELECT version()' && break; sleep 2; done
  ;;
duckdb)
  apt-get install -y -q python3-venv git
  python3 -m venv /opt/venv
  /opt/venv/bin/pip -q install "duckdb==$DUCKDB_VERSION" pyarrow
  mkdir -p /mnt/nvme/duck-tmp && chown -R ubuntu:ubuntu /mnt/nvme
  ;;
client)
  apt-get install -y -q python3-venv git
  python3 -m venv /opt/venv
  /opt/venv/bin/pip -q install httpx "pyspark[connect]==4.0.1" pyarrow pandas databricks-sql-connector databricks-sdk \
    "snowflake-connector-python[pandas]" boto3 pyiceberg duckdb   # duckdb: the Parquet copier of export-parquet.py
  ;;
nvme) ;;
*) echo "unknown role $ROLE" >&2; exit 64 ;;
esac
