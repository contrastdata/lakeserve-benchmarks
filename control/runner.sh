#!/usr/bin/env bash
# Continuous integration for the repositories in /srv/git: every branch head that has not been
# checked yet is checked on the build host, which this starts when needed and stops after it has
# been idle for IDLE_MINUTES if it started it. Results: /srv/ci/results/<repo>/<sha>.{status,log}.
# Run by ci.timer every two minutes; one run at a time.
set -uo pipefail
exec 9>/srv/ci/runner.lock
flock -n 9 || exit 0

source /srv/ci/lib.sh

# check REPO SHA BRANCH
check() {
  local repo=$1 sha=$2 branch=$3 out=/srv/ci/results/$1/$2
  mkdir -p "/srv/ci/results/$repo"
  if ! git -C "/srv/git/$repo.git" cat-file -e "$sha:ci/check.sh" 2> /dev/null && [ "$repo" = lakeserve ]; then
    echo skipped > "$out.status"; return
  fi
  ensure_build_host || { log "build host unreachable"; return; }
  log "checking $repo $branch $sha"
  echo running > "$out.status"
  local lakeserve_rev=origin/main fork_rev=origin/lakeserve arrow_rev=origin/lakeserve
  local script=ci/check.sh
  case $repo in
  lakeserve) lakeserve_rev=$sha ;;
  datafusion) fork_rev=$sha script=ci/check-fork.sh ;;
  arrow-rs) arrow_rev=$sha script=ci/check-arrow.sh ;;
  esac
  "${SSH[@]}" bash -s > "$out.log" 2>&1 <<SCRIPT
set -euo pipefail
. ~/.cargo/env
mkdir -p /mnt/nvme/ci && cd /mnt/nvme/ci
# The target dir grows with every branch built; start it afresh when the disk is filling.
[ \$(df --output=pcent /mnt/nvme | tail -1 | tr -dc 0-9) -lt 80 ] || rm -rf /mnt/nvme/ci-target
for r in lakeserve datafusion arrow-rs; do
  [ -d \$r ] || git clone -q $CI_SSH_USER@$CONTROL_IP:/srv/git/\$r.git \$r
  git -C \$r fetch -q origin '+refs/heads/*:refs/remotes/origin/*'
done
git -C lakeserve checkout -q -f --detach $lakeserve_rev
git -C datafusion checkout -q -f --detach $fork_rev
git -C arrow-rs checkout -q -f --detach $arrow_rev
# The forks' tests read the data in these submodules.
git -C datafusion submodule update -q --init testing parquet-testing
git -C arrow-rs submodule update -q --init testing parquet-testing
echo "lakeserve \$(git -C lakeserve rev-parse --short HEAD), fork \$(git -C datafusion rev-parse --short HEAD), arrow-rs \$(git -C arrow-rs rev-parse --short HEAD)"
cd lakeserve
CARGO_BUILD_JOBS=8 CARGO_TARGET_DIR=/mnt/nvme/ci-target $script
SCRIPT
  if [ $? -eq 0 ]; then echo pass > "$out.status"; else echo fail > "$out.status"; fi
  log "$repo $branch $sha: $(cat "$out.status")"
  date +%s > /srv/ci/last-job
}

ran=0
for repo in lakeserve datafusion arrow-rs; do
  # The list comes on fd 3: commands in a check may read standard input.
  while read -r sha branch <&3; do
    [ -e "/srv/ci/results/$repo/$sha.status" ] && continue
    check "$repo" "$sha" "$branch"
    ran=1
  done 3< <(git -C "/srv/git/$repo.git" for-each-ref --format='%(objectname) %(refname:short)' refs/heads)
done

# Stop the build host if CI started it and it has been idle long enough.
if [ $ran = 0 ] && [ -e /srv/ci/started-build-host ] && [ -e /srv/ci/last-job ] \
   && [ $(( $(date +%s) - $(cat /srv/ci/last-job) )) -gt $(( IDLE_MINUTES * 60 )) ]; then
  log "stopping the idle build host"
  aws ec2 stop-instances --instance-ids $BUILD_ID > /dev/null && rm -f /srv/ci/started-build-host
fi
