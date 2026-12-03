#!/bin/bash
# A self-hosted Lakeserve cluster for the benchmarks: one coordinator and N
# workers on NVMe-backed Graviton instances in us-west-2, reading and writing Iceberg
# tables in Glue's Iceberg REST catalog. It uses the Lakeserve bench account setup already there: instance profile
# lakeserve-node (S3 on lakeserve-* buckets, Glue on lakeserve* databases, secrets under lakeserve/) and the
# lakeserve-cluster security group (all traffic between its members). Clients reach the coordinator's HTTP endpoint
# (15080) from CLIENT_CIDR only, with a password kept in Secrets Manager.
#
#   scripts/infra/cluster.sh launch      WORKERS=4 WORKER_TYPE=m8gd.8xlarge COORD_TYPE=m8gd.xlarge [SPOT=1]
#   scripts/infra/cluster.sh grow        adds workers up to WORKERS (same WORKER_TYPE)
#   scripts/infra/cluster.sh status      prints the coordinator's URL and each node's state
#   scripts/infra/cluster.sh env         prints export lines for the runners (LAKESERVE_PASSWORD is read
#                                         from the secret by the eval, never echoed to the terminal)
#   scripts/infra/cluster.sh terminate   terminates every node and removes the client security group
#
# Needs an AWS session that can run instances and pass lakeserve-node. The region is
# CLUSTER_REGION (default us-west-2), not AWS_REGION, so a shell set up for another region still lands here.
set -euo pipefail

cmd="${1:?usage: cluster.sh launch|grow|status|env|terminate}"
here="$(cd "$(dirname "$0")" && pwd)"
export AWS_REGION="${CLUSTER_REGION:-us-west-2}" AWS_DEFAULT_REGION="${CLUSTER_REGION:-us-west-2}"
NAME="${NAME:-tpcdsbench}"
WORKERS="${WORKERS:-4}"
WORKER_TYPE="${WORKER_TYPE:-m8gd.8xlarge}"
COORD_TYPE="${COORD_TYPE:-m8gd.xlarge}"
SUBNET="${SUBNET:?set SUBNET, a subnet of the cluster VPC}"
CLUSTER_SG="${CLUSTER_SG:?set CLUSTER_SG, the security group that lets cluster members reach each other}"
PROFILE_NAME="${PROFILE_NAME:-lakeserve-node}"
BUCKET="${BUCKET:-${BENCH_BUCKET:?set BUCKET or BENCH_BUCKET, the benchmark bucket}}"
GLUE_DB="${GLUE_DB:-lakeserve_tpcds_bench_sf100}"
# The published runs resolved Canonical's `current` Ubuntu 24.04 arm64 image at launch (the exact image was not
# recorded). Reruns use this named image, looked up in the cluster's region.
AMI_NAME="${AMI_NAME:-ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-arm64-server-20261202}"
SECRET="lakeserve/${NAME}"
TAG="lakeserve-${NAME}"
VERSION="${LAKESERVE_VERSION:?set LAKESERVE_VERSION, the release to install without a leading v (such as 0.1.10)}"
SHA="$(curl -fsSL "https://lakeserve.contrastdb.com/$VERSION/lakeserve-linux-aarch64.tar.gz.sha256" | cut -d ' ' -f 1)"
ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"

nodes() {
  aws ec2 describe-instances --filters "Name=tag:cluster,Values=$TAG" "Name=instance-state-name,Values=pending,running" \
    --query "Reservations[].Instances[].[InstanceId,Tags[?Key=='Name']|[0].Value,InstanceType,State.Name,PrivateIpAddress,PublicIpAddress]" \
    --output text
}

coordinator_ip() { nodes | awk '$2 ~ /coordinator$/ {print $'"${1:-6}"'}'; }

# The node's Lakeserve: the release in VERSION, or with BINARY_S3 the build named in $BINARY_S3/active, which a loop
# on the node follows: it installs $BINARY_S3/<name>/lakeserve (checked against <name>/lakeserve.sha256), restarts
# the server, and reports "<name> <sha256>" at $BINARY_S3/status/<host>. `cluster.sh use <name>` switches builds.
binary_install() {
  if [ -z "${BINARY_S3:-}" ]; then
    cat <<EOF
tmp=\$(mktemp -d)
curl -fsSL "https://lakeserve.contrastdb.com/$VERSION/lakeserve-linux-aarch64.tar.gz" -o \$tmp/ls.tgz
echo "$SHA  \$tmp/ls.tgz" | sha256sum --check --strict -
tar -xzf \$tmp/ls.tgz -C \$tmp && install -m 755 \$tmp/lakeserve /usr/local/bin/lakeserve && rm -rf \$tmp
EOF
    return
  fi
  cat <<EOF
cat > /usr/local/bin/lakeserve-binary-sync <<'SYNC'
#!/bin/bash
set -euo pipefail
want=\$(/snap/bin/aws s3 cp "$BINARY_S3/active" - 2>/dev/null | tr -d '[:space:]')
[ -n "\$want" ] && [ "\$want" != "\$(cat /etc/lakeserve/active 2>/dev/null)" ] || exit 0
tmp=\$(mktemp -d)
/snap/bin/aws s3 cp --quiet "$BINARY_S3/\$want/lakeserve" \$tmp/lakeserve
echo "\$(/snap/bin/aws s3 cp "$BINARY_S3/\$want/lakeserve.sha256" - | cut -c1-64)  \$tmp/lakeserve" | sha256sum --check --strict -
install -m 755 \$tmp/lakeserve /usr/local/bin/lakeserve && rm -rf \$tmp
echo "\$want" > /etc/lakeserve/active
if systemctl is-enabled --quiet lakeserve 2>/dev/null; then systemctl restart lakeserve; fi
echo "\$want \$(sha256sum /usr/local/bin/lakeserve | cut -c1-64)" | /snap/bin/aws s3 cp - "$BINARY_S3/status/\$(hostname)"
SYNC
chmod 755 /usr/local/bin/lakeserve-binary-sync
until /usr/local/bin/lakeserve-binary-sync && [ -x /usr/local/bin/lakeserve ]; do sleep 5; done
cat > /etc/systemd/system/lakeserve-binary-sync.service <<'UNIT'
[Service]
ExecStart=/bin/bash -c 'while sleep 10; do /usr/local/bin/lakeserve-binary-sync || true; done'
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
EOF
}

user_data() {
  local role="$1" coordinator="${2:-}"
  cat <<EOF
#!/bin/bash
set -euxo pipefail
export AWS_REGION=$AWS_REGION
dev=\$(lsblk -dn -o NAME,MODEL | awk '/Instance Storage/ {print "/dev/"\$1; exit}')
mkfs.ext4 -F -q -E nodiscard "\$dev" && mkdir -p /mnt/nvme && mount -o noatime "\$dev" /mnt/nvme
sysctl -q -w vm.dirty_ratio=80 vm.dirty_background_ratio=5
snap install aws-cli --classic
useradd --system --no-create-home --shell /usr/sbin/nologin lakeserve
mkdir -p /mnt/nvme/cache /etc/lakeserve && chown -R lakeserve:lakeserve /mnt/nvme
$(binary_install)
umask 077
secret=\$(/snap/bin/aws secretsmanager get-secret-value --secret-id '$SECRET' --query SecretString --output text)
python3 -c 'import json,sys; print(json.loads(sys.argv[1])["mesh_secret"], end="")' "\$secret" > /etc/lakeserve/mesh-secret
password=\$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["password"])' "\$secret")
salt=\$(head -c 512 /dev/urandom | tr -dc 'A-Za-z0-9' | head -c 24)
hex=\$(printf '%s%s' "\$salt" "\$password" | sha256sum | cut -d ' ' -f 1)
printf 'sha256:%s:%s\n' "\$(printf '%s' "\$salt" | base64 -w 0)" "\$(printf '%b' "\$(sed 's/../\\\\x&/g' <<< "\$hex")" | base64 -w 0)" > /etc/lakeserve/password
unset secret password salt hex
volume=\$(df -P -B1 /mnt/nvme | awk 'NR == 2 {print \$2}')
cat > /etc/lakeserve/env <<ENV
LAKESERVE_CATALOG__LIST='[{name="glue",type="iceberg_rest",uri="https://glue.$AWS_REGION.amazonaws.com/iceberg",warehouse="$ACCOUNT",sigv4_region="$AWS_REGION",sigv4_service="glue",warehouse_location="s3://$BUCKET/tpcds-bench/iceberg"}]'
LAKESERVE_CATALOG__DEFAULT_CATALOG=glue
LAKESERVE_BLOCK_CACHE__DISK__PATH=/mnt/nvme/cache
LAKESERVE_BLOCK_CACHE__DISK__SIZE=\$(( volume * 60 / 100 ))
LAKESERVE_MEMORY__FRACTION=0.85
TMPDIR=/mnt/nvme
AWS_REGION=$AWS_REGION
RUST_LOG=info
ENV
chown -R lakeserve:lakeserve /etc/lakeserve
token=\$(curl -fsS -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')
ip=\$(curl -fsS -H "X-aws-ec2-metadata-token: \$token" http://169.254.169.254/latest/meta-data/local-ipv4)
if [ "$role" = coordinator ]; then
  exec_line="/usr/local/bin/lakeserve coordinator --address 0.0.0.0:15002 --http-address 0.0.0.0:15080 --metrics-address 0.0.0.0:9464 --mesh-address 0.0.0.0:15010 --mesh-secret-file /etc/lakeserve/mesh-secret --password-file /etc/lakeserve/password"
else
  exec_line="/usr/local/bin/lakeserve worker --coordinator $coordinator:15010 --mesh-secret-file /etc/lakeserve/mesh-secret --id \$(hostname) --mesh-address \$ip:15011 --metrics-address 0.0.0.0:9464"
fi
cat > /etc/systemd/system/lakeserve.service <<UNIT
[Unit]
After=network-online.target
[Service]
User=lakeserve
EnvironmentFile=/etc/lakeserve/env
WorkingDirectory=/mnt/nvme
ExecStart=\$exec_line
Restart=always
LimitNOFILE=1048576
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload && systemctl enable --now lakeserve
[ -z "${BINARY_S3:-}" ] || systemctl enable --now lakeserve-binary-sync
EOF
}

launch() {
  local type="$1" name="$2" data="$3" sgs="$4" market=()
  # SPOT=1 runs workers as one-time Spot instances, which draw on the separate Spot vCPU quota.
  if [ "${SPOT:-0}" = 1 ] && [[ "$name" == *worker* ]]; then
    market=(--instance-market-options 'MarketType=spot,SpotOptions={SpotInstanceType=one-time,InstanceInterruptionBehavior=terminate}')
  fi
  aws ec2 run-instances --image-id "$AMI" --instance-type "$type" --subnet-id "$SUBNET" --security-group-ids $sgs ${EXTRA_SGS:-} "${market[@]}" \
    --key-name tpcds-bench --iam-instance-profile "Name=$PROFILE_NAME" --user-data "$data" --metadata-options HttpTokens=required \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3,DeleteOnTermination=true}' \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$name},{Key=cluster,Value=$TAG},{Key=purpose,Value=tpcds-bench}]" \
    --query 'Instances[0].InstanceId' --output text
}

case "$cmd" in
  launch)
    [ -z "$(nodes)" ] || { echo "$TAG already has nodes:"; nodes; exit 1; }
    AMI="$(aws ec2 describe-images --owners 099720109477 --filters "Name=name,Values=$AMI_NAME" --query 'Images[0].ImageId' --output text)"
    if ! aws secretsmanager describe-secret --secret-id "$SECRET" >/dev/null 2>&1; then
      aws secretsmanager create-secret --name "$SECRET" --description "Lakeserve $TAG client password and mesh secret" \
        --secret-string "$(python3 -c 'import json,secrets; print(json.dumps({"password": secrets.token_urlsafe(24), "mesh_secret": secrets.token_urlsafe(32)}))')" >/dev/null
    fi
    aws glue get-database --name "$GLUE_DB" >/dev/null 2>&1 || aws glue create-database --database-input "Name=$GLUE_DB,Description=Lakeserve benchmark"
    vpc="$(aws ec2 describe-subnets --subnet-ids "$SUBNET" --query 'Subnets[0].VpcId' --output text)"
    client_sg="$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$TAG-client" "Name=vpc-id,Values=$vpc" --query 'SecurityGroups[0].GroupId' --output text)"
    if [ "$client_sg" = None ]; then
      client_sg="$(aws ec2 create-security-group --group-name "$TAG-client" --description "Benchmark clients to the $TAG coordinator" --vpc-id "$vpc" --query GroupId --output text)"
    fi
    cidr="${CLIENT_CIDR:-$(curl -fsS https://checkip.amazonaws.com)/32}"
    aws ec2 authorize-security-group-ingress --group-id "$client_sg" \
      --ip-permissions "IpProtocol=tcp,FromPort=15080,ToPort=15080,IpRanges=[{CidrIp=$cidr,Description=Lakeserve bench client}]" >/dev/null 2>&1 || true
    coord="$(launch "$COORD_TYPE" "$TAG-coordinator" "$(user_data coordinator)" "$CLUSTER_SG $client_sg")"
    aws ec2 wait instance-running --instance-ids "$coord"
    coord_ip="$(aws ec2 describe-instances --instance-ids "$coord" --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)"
    for i in $(seq 1 "$WORKERS"); do
      launch "$WORKER_TYPE" "$TAG-worker-$i" "$(user_data worker "$coord_ip")" "$CLUSTER_SG" >/dev/null
    done
    echo "launched $TAG: coordinator $COORD_TYPE, $WORKERS x $WORKER_TYPE; Lakeserve $VERSION"
    nodes
    ;;
  grow)
    # Add workers until there are WORKERS of them (after a launch cut short by the vCPU quota, for example).
    AMI="$(aws ec2 describe-images --owners 099720109477 --filters "Name=name,Values=$AMI_NAME" --query 'Images[0].ImageId' --output text)"
    coord_ip="$(coordinator_ip 5)"
    [ -n "$coord_ip" ] || { echo "$TAG has no coordinator; run launch" >&2; exit 1; }
    for i in $(seq 1 "$WORKERS"); do
      nodes | awk '{print $2}' | grep -qx "$TAG-worker-$i" && continue
      launch "$WORKER_TYPE" "$TAG-worker-$i" "$(user_data worker "$coord_ip")" "$CLUSTER_SG" >/dev/null
    done
    nodes
    ;;
  status)
    nodes
    ip="$(coordinator_ip)"
    [ -n "$ip" ] && echo "coordinator: http://$ip:15080"
    ;;
  env)
    echo "export LAKESERVE_URL=http://$(coordinator_ip):15080 LAKESERVE_NAMESPACE=glue.$GLUE_DB"
    echo "export LAKESERVE_PASSWORD=\"\$(aws secretsmanager get-secret-value --region $AWS_REGION --secret-id $SECRET --query SecretString --output text | python3 -c 'import json,sys; print(json.load(sys.stdin)[\"password\"])')\""
    ;;
  terminate)
    ids="$(nodes | awk '{print $1}')"
    if [ -n "$ids" ]; then
      aws ec2 terminate-instances --instance-ids $ids >/dev/null
      aws ec2 wait instance-terminated --instance-ids $ids
    fi
    vpc="$(aws ec2 describe-subnets --subnet-ids "$SUBNET" --query 'Subnets[0].VpcId' --output text)"
    client_sg="$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$TAG-client" "Name=vpc-id,Values=$vpc" --query 'SecurityGroups[0].GroupId' --output text)"
    [ "$client_sg" = None ] || aws ec2 delete-security-group --group-id "$client_sg"
    echo "terminated $TAG (the Glue database $GLUE_DB, its tables and the secret $SECRET are kept)"
    ;;
  publish)
    # cluster.sh publish <name> <binary>: uploads a Linux ARM64 build for `use`.
    : "${BINARY_S3:?publish needs BINARY_S3}"
    name="${2:?usage: cluster.sh publish <name> <binary>}" binary="${3:?usage: cluster.sh publish <name> <binary>}"
    aws s3 cp --quiet "$binary" "$BINARY_S3/$name/lakeserve"
    sha256sum "$binary" | cut -c1-64 | aws s3 cp - "$BINARY_S3/$name/lakeserve.sha256"
    echo "published $name: $(sha256sum "$binary" | cut -c1-64)"
    ;;
  use)
    # cluster.sh use <name>: every node installs that build and restarts; waits until all report it.
    : "${BINARY_S3:?use needs BINARY_S3}"
    name="${2:?usage: cluster.sh use <name>}"
    sha="$(aws s3 cp "$BINARY_S3/$name/lakeserve.sha256" - | cut -c1-64)"
    printf '%s\n' "$name" | aws s3 cp - "$BINARY_S3/active"
    count="$(nodes | wc -l)"
    for _ in $(seq 1 120); do
      ready=0
      for host in $(nodes | awk '{print "ip-" $5}' | tr . -); do
        [ "$(aws s3 cp "$BINARY_S3/status/$host" - 2>/dev/null)" = "$name $sha" ] && ready=$((ready + 1))
      done
      [ "$ready" = "$count" ] && { echo "all $count nodes run $name ($sha)"; exit 0; }
      sleep 5
    done
    echo "only $ready of $count nodes report $name" >&2; exit 1
    ;;
  *) echo "usage: cluster.sh launch|grow|status|env|terminate|publish|use" >&2; exit 64 ;;
esac
