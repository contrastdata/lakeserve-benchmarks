#!/bin/bash
# drive.sh STEP...: driver-host side of the main-refresh run (current Lakeserve main on 4 workers).
#   client                launch the bench client (m8gd.xlarge on-demand, tag cluster=lakeserve-mainref-client)
#   setup                 upload the kit, queries, oracle and connection settings to the client
#   use:BUILD             every node runs BUILD (sha256 checked on each node), 4 workers registered
#   rung:SF:CFG:STEPS:ENV one ladder rung (rung.sh on the client), worker guard before and after
#   rep:SF:QS:SEEDS:ROUNDS alternating repeats main,pub,main,pub... (4 passes per session, pass 0 dropped)
#   pull                  copy the client's runs, metrics and kept answers to the driver host
set -uo pipefail
export AWS_REGION=us-west-2 CLUSTER_REGION=us-west-2 BINARY_S3=s3://${BENCH_BUCKET}/tmp/bench-mainref/bin
cd "$(dirname "$0")"
K="-i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o ServerAliveInterval=30"
cip() { aws ec2 describe-instances --filters Name=tag:cluster,Values=lakeserve-mainref-client Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].PublicIpAddress' --output text; }
CIP=$(cip)
C="ssh $K ubuntu@$CIP"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
workers() { ./cluster.sh status | awk '$2 ~ /-worker-/ && $4 == "running"' | wc -l; }
sync_nodes() {
  ./cluster.sh status | awk '$2 ~ /coordinator$/ {print $5}' > nodes.txt
  ./cluster.sh status | awk '$2 ~ /-worker-/ {print $5}' | sort -V >> nodes.txt
  scp $K -q nodes.txt ubuntu@$CIP:/opt/bench/nodes.txt
}
remote() {
  local name=$1 cmd=$2
  $C "cd /opt/bench && rm -f runs/$name.done && setsid nohup bash -c '$cmd > runs/$name.log 2>&1; echo rc=\$? >> runs/$name.log; touch runs/$name.done' >/dev/null 2>&1 < /dev/null &"
  until $C "test -f /opt/bench/runs/$name.done" 2>/dev/null; do sleep 20; done
  $C "tail -2 /opt/bench/runs/$name.log"
}
registered() {
  ssh $K ubuntu@$(./cluster.sh status | awk '$2 ~ /coordinator$/ {print $6}') 'pid=$(systemctl show -p MainPID --value lakeserve); j=$(sudo journalctl _PID=$pid --no-pager -o cat); echo $(( $(grep -c "mesh worker .* registered" <<< "$j") - $(grep -c "mesh worker at .* left" <<< "$j") ))' 2>/dev/null
}
pull() {
  mkdir -p pulled
  $C 'cd /opt/bench && tar -czf - runs metrics results 2>/dev/null' > pulled/latest.tgz.tmp && mv pulled/latest.tgz.tmp pulled/latest.tgz
  rm -rf pulled/x && mkdir -p pulled/x && tar -xzf pulled/latest.tgz -C pulled/x
}
use() {
  local b=$1 sha got
  [ "$(workers)" = 4 ] || { log "ABORT: $(workers) workers running"; return 1; }
  sync_nodes
  ./cluster.sh use $b || { log "ABORT: nodes not on $b"; return 1; }
  sha=$(aws s3 cp $BINARY_S3/$b/lakeserve.sha256 - | cut -c1-64)
  got=$($C 'for h in $(cat /opt/bench/nodes.txt); do ssh -i ~/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 ubuntu@$h "sha256sum /usr/local/bin/lakeserve" | cut -c1-64; done' | sort | uniq -c)
  log "node shas: $(echo $got)"
  [ "$(echo "$got" | wc -l)" = 1 ] && echo "$got" | grep -q "$sha" && [ "$(echo $got | awk '{print $1}')" = 5 ] || { log "ABORT: sha mismatch"; return 1; }
  for i in $(seq 1 30); do [ "$(registered)" = 4 ] && break; sleep 5; done
  [ "$(registered)" = 4 ] || { log "ABORT: $(registered) workers registered"; return 1; }
  $C "cd /opt/bench && sed -i 's/LAKESERVE_BUILD=[^ ]*/LAKESERVE_BUILD=$b-${sha:0:8}/' ls.env && grep -o 'LAKESERVE_BUILD=[^ ]*' ls.env"
}
for step in "$@"; do
  IFS=: read -r kind a1 a2 a3 a4 a5 <<< "$step"
  case $kind in
    client)
      [ "$CIP" = None ] || { log "client already running: $CIP"; continue; }
      AMI=$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id --query Parameter.Value --output text)
      id=$(aws ec2 run-instances --image-id "$AMI" --instance-type m8gd.xlarge --subnet-id "$SUBNET" --security-group-ids "$CLUSTER_SG" "$EXTRA_SG" \
        --key-name tpcds-bench --user-data file://client-ud.sh --metadata-options HttpTokens=required \
        --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3,DeleteOnTermination=true}' \
        --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=lakeserve-mainref-client},{Key=cluster,Value=lakeserve-mainref-client},{Key=purpose,Value=tpcds-bench}]" \
        --query 'Instances[0].InstanceId' --output text)
      echo "$id $(date -u +%FT%TZ)" >> client.id; aws ec2 wait instance-running --instance-ids $id; log "client $id running";;
    setup)
      sync_nodes
      until $C 'test -f /var/tmp/ready' 2>/dev/null; do sleep 10; done
      scp $K -q $HOME/.ssh/tpcds-bench.pem ubuntu@$CIP:.ssh/tpcds-bench.pem
      $C 'chmod 600 ~/.ssh/tpcds-bench.pem; mkdir -p /opt/bench/runs /opt/bench/metrics /opt/bench/oracle/nl /opt/bench/oracle/sp'
      tar -czf /tmp/mainref-kit.tgz tpcds_bench.py rung.sh compare.py oracle_check.py -C ../../.. queries/lakeserve
      scp $K -q /tmp/mainref-kit.tgz ubuntu@$CIP:/opt/bench/kit.tgz
      O=../../../raw/files
      scp $K -q $O/duckdb_nl-sf100-sf1000.tar.zst $O/duckdb_sp-sf100.tar.zst $O/duckdb_sp-sf1000.tar.zst ubuntu@$CIP:/opt/bench/
      $C 'cd /opt/bench && tar -xzf kit.tgz && chmod +x rung.sh && sudo apt-get install -y -qq zstd >/dev/null && zstd -dc duckdb_nl-sf100-sf1000.tar.zst | tar -x -C oracle/nl && zstd -dc duckdb_sp-sf100.tar.zst | tar -x -C oracle/sp && zstd -dc duckdb_sp-sf1000.tar.zst | tar -x -C oracle/sp && ls oracle/nl oracle/sp'
      coord=$(head -1 nodes.txt)
      pw=$(aws secretsmanager get-secret-value --secret-id lakeserve/mainref --query SecretString --output text | python3 -c 'import json,sys; print(json.load(sys.stdin)["password"])')
      printf 'export LAKESERVE_URL=http://%s:15080 LAKESERVE_PASSWORD=%q LAKESERVE_BUILD=unset\n' "$coord" "$pw" | $C 'umask 077; cat > /opt/bench/ls.env'
      unset pw
      log "setup done: client $CIP, coordinator $coord";;
    use) use $a1 || exit 1;;
    rung)
      sf=$a1 cfg=$a2 steps=$a3 envs=${a4//+/ }
      log "rung sf$sf $cfg start ($steps; $envs)"
      remote ls$sf-$cfg "$envs ./rung.sh $sf $cfg $steps"
      n=$(registered); log "rung sf$sf $cfg done: $(workers) workers running, $n registered; $($C "cat /opt/bench/runs/lakeserve-sf$sf-$cfg-*.jsonl | grep -c '\"error\"'") error rows"
      pull
      [ "$n" = 4 ] || { log "MEMBERSHIP CHANGED during sf$sf $cfg"; exit 1; };;
    rep)
      sf=$a1 qs=$a2 seeds=$a3 rounds=${a4:-2} builds=${a5:-main,pub}
      for round in $(seq 1 $rounds); do for b in ${builds//,/ }; do
        use $b || exit 1
        sleep 20
        remote rep$sf-$b-$round ". ./ls.env && /opt/venv/bin/python tpcds_bench.py lakeserve --sf $sf --config rep-$b-r$round --phase rep --seeds $seeds --queries $qs --passes 4 --timeout 1800 --name rep-$b --keep /opt/bench/results/rep --out runs/lakeserve-sf$sf-rep.jsonl"
        log "rep sf$sf $b round $round done: $(registered) registered"
      done; done
      pull;;
    pull) pull;;
  esac
done
log DRIVE-DONE
