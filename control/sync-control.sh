#!/usr/bin/env bash
# Fast-forwards the control host's main lines to GitHub's: Lakeserve's main, the forks'
# lakeserve, and the main of the benchmarks, whose nightly checks the control host runs. Run it
# from a machine that can read the GitHub repositories and reach the control host over SSH; the
# control host itself holds no GitHub credentials.
# Usage: control/sync-control.sh [CONTROL]   (CONTROL: the control host's SSH name,
# CI_CONTROL_HOST of internal.env by default)
set -euo pipefail
source "$(dirname "$0")/internal-env.sh"
control=${1:-$CI_CONTROL_HOST}

# sync REPO BRANCH URL
sync() {
  local repo=$1 branch=$2 url=$3 tmp
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' RETURN
  git init -q --bare "$tmp"
  # The control host holds the history up to its own main line, so the commits since are enough.
  git -C "$tmp" fetch -q --depth=200 "$url" "$branch"
  git -C "$tmp" push -q "$control:/srv/git/$repo.git" "FETCH_HEAD:refs/heads/github/$branch"
  # control/pre-receive rejects pushes to the main line, so it moves on the host itself, and
  # only forward.
  ssh "$control" "set -e; cd /srv/git/$repo.git
    old=\$(git rev-parse $branch); new=\$(git rev-parse github/$branch)
    git update-ref -d refs/heads/github/$branch
    git merge-base --is-ancestor \$old \$new || { echo '$repo $branch: GitHub is not ahead of the control host' >&2; exit 1; }
    git update-ref refs/heads/$branch \$new \$old
    echo \"$repo $branch: \$(git rev-parse --short \$old) -> \$(git rev-parse --short \$new)\""
}

sync lakeserve main https://github.com/contrastdata/lakeserve.git
sync datafusion lakeserve https://github.com/contrastdata/datafusion.git
sync arrow-rs lakeserve https://github.com/contrastdata/arrow-rs.git
sync lakeserve-benchmarks main https://github.com/contrastdata/lakeserve-benchmarks.git
