#!/bin/bash
# rung.sh SF CONFIG [STEPS]: one ladder rung for Lakeserve, run on the bench client.
# Published ladder protocol (ladder.sh: cold, warm, fuzz) plus the 2026-11-28 cold standard (coldfair.sh):
#   s3cold:   stop every node, wipe its block cache, drop the OS page cache, start; one pass of qual (= published "cold")
#   warm:     WARM_PASSES more passes of qual (reuse.rows=false; other reuse as shipped; caches as warmed)
#   fuzz:     one pass of each of FUZZ_SEEDS, caches warm, same processes as warm (as published)
#   nvmecold: stop every node, KEEP its block cache on NVMe, drop the OS page cache, start; one pass of qual
#   warmnoreuse: NOREUSE_PASSES passes with lakeserve.reuse.enabled=false (no cross-query reuse of any kind)
# Object-store and block-cache counters are scraped from every node right before and after each timed phase.
set -euo pipefail
SF=$1 CONFIG=$2 STEPS=${3:-s3cold,warm,fuzz,nvmecold}
cd /opt/bench; mkdir -p runs metrics
. ./ls.env
S="ssh -i $HOME/.ssh/tpcds-bench.pem -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
log() { echo "[$(date -u +%FT%TZ)] $*"; }
snap() {
  for h in $(cat nodes.txt); do
    curl -fsS --max-time 10 http://$h:9464/metrics | grep -E '^lakeserve_(object_store_|block_cache_disk_read_bytes_total|block_cache_disk_write_bytes_total|block_cache_completed_bytes_total|block_cache_disk_blocking_read_bytes_total|reuse_)' | sed "s/^/$h /" || echo "$h SCRAPE-FAILED"
  done > metrics/sf$SF-$CONFIG-$1.txt
}
cachesize() { for h in $(cat nodes.txt); do echo "$h $($S ubuntu@$h 'sudo du -sb /mnt/nvme/cache 2>/dev/null | cut -f1; sudo find /mnt/nvme/cache -type f | wc -l' | tr '\n' ' ')"; done > metrics/sf$SF-$CONFIG-$1-du.txt; }
restart() {
  local wipe=$1
  for h in $(cat nodes.txt); do $S ubuntu@$h 'sudo systemctl stop lakeserve' & done; wait
  if [ $wipe = 1 ]; then
    for h in $(cat nodes.txt); do $S ubuntu@$h 'sudo bash -c "rm -rf /mnt/nvme/cache/* /mnt/nvme/lakeserve-cache/*"; sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null' & done; wait
  else
    for h in $(cat nodes.txt); do $S ubuntu@$h 'sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null' & done; wait
  fi
  for h in $(cat nodes.txt); do $S ubuntu@$h 'grep -E "^(Cached|Buffers):" /proc/meminfo | tr -s " " | tr "\n" " "; echo' | sed "s/^/$h /"; done > metrics/sf$SF-$CONFIG-restart-wipe$wipe-meminfo.txt
  $S ubuntu@$(head -1 nodes.txt) 'sudo systemctl start lakeserve'; sleep 3
  for h in $(tail -n +2 nodes.txt); do $S ubuntu@$h 'sudo systemctl start lakeserve' & done; wait
  for i in $(seq 1 60); do /opt/venv/bin/python tpcds_bench.py lakeserve --sf $SF --ping >/dev/null 2>&1 && break; sleep 5; done
  sleep 20
}
run() { local tag=$1; shift; /opt/venv/bin/python tpcds_bench.py lakeserve --sf $SF --config $CONFIG-$tag --timeout ${TIMEOUT:-900} --out runs/lakeserve-sf$SF-$CONFIG-$tag.jsonl --keep /opt/bench/results/$CONFIG-$tag "$@"; }
log "start sf$SF $CONFIG $STEPS"
case ",$STEPS," in *,s3cold,*)
  restart 1; cachesize s3cold-pre; snap s3cold-pre; log "s3cold reset done"
  run s3cold --phase cold --seeds qual --passes 1; snap s3cold-post; log "s3cold done";; esac
case ",$STEPS," in *,warm,*)
  snap warm-pre; run warm --phase warm --seeds qual --passes ${WARM_PASSES:-3}; snap warm-post; log "warm done";; esac
case ",$STEPS," in *,fuzz,*)
  snap fuzz-pre; run fuzz --phase fuzz --seeds ${FUZZ_SEEDS:-11,23,37,59} --passes 1; snap fuzz-post; log "fuzz done";; esac
case ",$STEPS," in *,nvmecold,*)
  cachesize nvmecold-pre; restart 0; snap nvmecold-pre; log "nvmecold reset done"
  run nvmecold --phase cold --seeds qual --passes 1; snap nvmecold-post; log "nvmecold done";; esac
case ",$STEPS," in *,warmnoreuse,*)
  snap warmnoreuse-pre; export LS_REUSE_OFF=1; run warmnoreuse --phase warm --seeds qual --passes ${NOREUSE_PASSES:-1}; unset LS_REUSE_OFF; snap warmnoreuse-post; log "warmnoreuse done";; esac
log "done sf$SF $CONFIG"
