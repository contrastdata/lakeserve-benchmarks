#!/bin/bash
# host.sh: what every host of a nightly run does; its user data (nightly/orchestrate.py) starts it as root with
#   RUN_S3    the run's prefix, s3://DATA/nightly/runs/RUN
#   TOPOLOGY  single (one standalone server) or multi (a coordinator and its workers)
#   ROLE      standalone, coordinator, worker or client
# Every host checks out this repository at the run's commit and writes scripts/config.env from the run's input and
# the addresses in TOPOLOGY/hosts.json. A server installs Lakeserve with scripts/setup.sh (the single-node
# standalone server first builds it, for both topologies, and keeps the build under bin/), says it is ready, and waits
# for the client. The client waits for every server, runs scripts/run.sh for each job of the plan, uploads each job's
# results as it finishes, then writes DONE. A host that fails writes FAILED-<role>-<host> and its log, and shuts down;
# every host shuts itself down when the run ends, and at the latest at the watchdog its user data set.
set -Eeuo pipefail
exec > >(tee -a /root/host.log) 2>&1
OUT=$RUN_S3/$TOPOLOGY/output
ME=$ROLE-$(hostname)
TGZ=/root/lakeserve-linux-aarch64.tar.gz
log() { echo "[$(date -u +%FT%TZ)] $*"; }
fail() {
  trap - ERR
  log "FAILED: $*"
  aws s3 cp --only-show-errors /root/host.log "$OUT/host-$ME.log" || true
  echo "$ME: $*" | aws s3 cp - "$OUT/FAILED-$ME" || true
  shutdown -h now
  exit 1
}
trap 'fail "line $LINENO: $BASH_COMMAND"' ERR

log "$ME starting ($TOPOLOGY)"
mkdir -p /root/input
aws s3 cp --only-show-errors --recursive "$RUN_S3/input" /root/input
set -a; . /root/input/meta.env; . /root/input/secrets.env; set +a
export DEBIAN_FRONTEND=noninteractive
apt-get update -q >/dev/null
apt-get install -y -q git python3 >/dev/null
git clone -q "https://github.com/$BENCH_REPO" /root/bench
git -C /root/bench checkout -q "$BENCH_SHA"
cd /root/bench
until aws s3 cp --only-show-errors "$RUN_S3/$TOPOLOGY/hosts.json" /root/hosts.json 2>/dev/null; do sleep 10; done
h() { python3 -c 'import json, sys; print(" ".join(json.load(open("/root/hosts.json"))[sys.argv[1]]))' "$1"; }
cat > scripts/config.env <<ENV
REGION=$REGION
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
BUCKET=$BUCKET
VPC_CIDR=172.31.0.0/16
SSH_KEY=/root/.ssh/id_ed25519
LS1="$(h standalone)"
LSC="$(h coordinator)"
LSW="$(h workers)"
LS_PASSWORD=$LS_PASSWORD
MESH_SECRET=$MESH_SECRET
LS_BUILD=main-${LS_SHA:0:9}
TIMEOUT=$TIMEOUT
COLD_PASSES=${COLD_PASSES:-1}
COLD_EACH=${COLD_EACH:-0}
ENV

# Lakeserve at LS_SHA, built as the release workflow builds it (profile fast-release), on the instance-store disks.
build() {
  log "building Lakeserve ${LS_SHA:0:9}"
  apt-get install -y -q build-essential clang cmake pkg-config libssl-dev protobuf-compiler libprotobuf-dev >/dev/null
  (cd scripts && bash setup.sh nvme)
  export CARGO_HOME=/mnt/nvme/build/cargo RUSTUP_HOME=/mnt/nvme/build/rustup
  curl -sSf https://sh.rustup.rs | sh -s -- -y -q --default-toolchain "$RUST_TOOLCHAIN" --profile minimal --no-modify-path
  git clone -q --filter=blob:none "https://github.com/$LS_REPO" /mnt/nvme/build/lakeserve
  git -C /mnt/nvme/build/lakeserve checkout -q "$LS_SHA"
  (cd /mnt/nvme/build/lakeserve && CARGO_INCREMENTAL=0 CARGO_TARGET_DIR=/mnt/nvme/build/target \
    "$CARGO_HOME/bin/cargo" build -q --locked --profile fast-release -p lakeserve)
  tar -czf "$TGZ" -C /mnt/nvme/build/target/fast-release lakeserve
  aws s3 cp --only-show-errors "$TGZ" "$RUN_S3/bin/lakeserve-linux-aarch64.tar.gz"
  # The disks go to the block cache, and the run starts with nothing of the build in memory.
  rm -rf /mnt/nvme/build
  sync && echo 3 > /proc/sys/vm/drop_caches
  log "built $(tar -xzOf "$TGZ" lakeserve > /tmp/ls && chmod +x /tmp/ls && /tmp/ls --version)"
}

server() {
  install -d -m 700 -o ubuntu -g ubuntu /home/ubuntu/.ssh
  cat /root/input/client_key.pub >> /home/ubuntu/.ssh/authorized_keys
  chown ubuntu:ubuntu /home/ubuntu/.ssh/authorized_keys && chmod 600 /home/ubuntu/.ssh/authorized_keys
  if ! aws s3 cp --only-show-errors "$RUN_S3/bin/lakeserve-linux-aarch64.tar.gz" "$TGZ" 2>/dev/null; then
    [ "$ROLE" = standalone ] || fail "no Lakeserve build for this run"
    build
  fi
  case $ROLE in
    standalone) (cd scripts && LS_TARBALL=$TGZ bash setup.sh lakeserve-standalone) ;;
    coordinator) (cd scripts && LS_TARBALL=$TGZ bash setup.sh lakeserve-coordinator) ;;
    worker) (cd scripts && LS_TARBALL=$TGZ bash setup.sh lakeserve-worker "$(h coordinator)") ;;
  esac
  echo ready | aws s3 cp - "$RUN_S3/$TOPOLOGY/ready/$ME"
  log "ready; waiting for the client to finish"
  until aws s3 ls "$OUT/DONE" >/dev/null 2>&1 || [ -n "$(aws s3 ls "$OUT/FAILED" 2>/dev/null)" ]; do sleep 30; done
  aws s3 cp --only-show-errors /root/host.log "$OUT/host-$ME.log" || true
  shutdown -h now
}

client() {
  install -d -m 700 /root/.ssh
  install -m 600 /root/input/client_key /root/.ssh/id_ed25519
  (cd scripts && bash setup.sh client)
  python3 harness/suites.py
  mkdir -p runs
  n=$(( $(h standalone | wc -w) + $(h coordinator | wc -w) + $(h workers | wc -w) ))
  log "waiting for $n server(s)"
  until [ "$(aws s3 ls "$RUN_S3/$TOPOLOGY/ready/" 2>/dev/null | wc -l)" -ge "$n" ]; do
    [ -z "$(aws s3 ls "$OUT/FAILED" 2>/dev/null)" ] || fail "a server failed"
    sleep 15
  done
  target=$([ "$TOPOLOGY" = single ] && echo ls-single || echo ls-4w)
  failed=0
  for job in $JOBS; do
    suite=${job%%:*} sf=${job##*:}
    log "start $target $suite sf$sf"
    if bash scripts/run.sh "$target" "$suite" "$sf" > "runs/$suite-sf$sf-$target.log" 2>&1; then
      log "done $target $suite sf$sf"
    else
      failed=$((failed + 1)); log "FAILED $target $suite sf$sf"; tail -20 "runs/$suite-sf$sf-$target.log"
    fi
    for f in "runs/$suite-sf$sf-$target.jsonl" "runs/$suite-sf$sf-$target.log"; do
      [ -f "$f" ] && aws s3 cp --only-show-errors "$f" "$OUT/"
    done
  done
  aws s3 cp --only-show-errors /root/host.log "$OUT/host-$ME.log"
  echo "jobs failed: $failed" | aws s3 cp - "$OUT/DONE"
  shutdown -h now
}

case $ROLE in
  standalone|coordinator|worker) server ;;
  client) client ;;
  *) fail "unknown role $ROLE" ;;
esac
