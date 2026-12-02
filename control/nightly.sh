#!/usr/bin/env bash
# Runs the nightly checks of contrastdata/lakeserve-benchmarks (its ci/nightly.sh, at the head of
# its main) for the head of main here on the build host, after any per-commit checks.
# Results: /srv/ci/results/nightly/<date>-<sha>.{status,log}. Run daily by ci-nightly.timer.
set -uo pipefail
exec 9>/srv/ci/runner.lock
flock 9
source /srv/ci/lib.sh

sha=$(git -C /srv/git/lakeserve.git rev-parse refs/heads/main)
out=/srv/ci/results/nightly/$(date -u +%F)-${sha:0:12}
mkdir -p /srv/ci/results/nightly
ensure_build_host || { log "nightly: build host unreachable"; exit 1; }
log "nightly on main $sha"
echo running > "$out.status"
"${SSH[@]}" bash -s > "$out.log" 2>&1 <<SCRIPT
set -euo pipefail
. ~/.cargo/env
mkdir -p /mnt/nvme/ci && cd /mnt/nvme/ci
# The target dir grows with every branch built; start it afresh when the disk is filling.
[ \$(df --output=pcent /mnt/nvme | tail -1 | tr -dc 0-9) -lt 80 ] || rm -rf /mnt/nvme/ci-target
for r in lakeserve datafusion arrow-rs lakeserve-benchmarks; do
  [ -d \$r ] || git clone -q $CI_SSH_USER@$CONTROL_IP:/srv/git/\$r.git \$r
  git -C \$r fetch -q origin '+refs/heads/*:refs/remotes/origin/*'
done
# The per-commit checks share these checkouts, and a build can leave Cargo.lock changed.
git -C lakeserve checkout -q -f --detach $sha
git -C datafusion checkout -q -f --detach origin/lakeserve
git -C arrow-rs checkout -q -f --detach origin/lakeserve
git -C lakeserve-benchmarks checkout -q -f --detach origin/main
echo "lakeserve \$(git -C lakeserve rev-parse --short HEAD), fork \$(git -C datafusion rev-parse --short HEAD), arrow-rs \$(git -C arrow-rs rev-parse --short HEAD), benchmarks \$(git -C lakeserve-benchmarks rev-parse --short HEAD)"
cd lakeserve-benchmarks
CARGO_BUILD_JOBS=8 CARGO_TARGET_DIR=/mnt/nvme/ci-target ci/nightly.sh
SCRIPT
if [ $? -eq 0 ]; then echo pass > "$out.status"; else echo fail > "$out.status"; fi
log "nightly $sha: $(cat "$out.status")"
date +%s > /srv/ci/last-job
