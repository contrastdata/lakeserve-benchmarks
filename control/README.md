# Continuous integration for Lakeserve

Lakeserve and its forks of DataFusion and arrow-rs land on GitHub, through pull requests
squash-merged into `contrastdata/lakeserve` `main`, `contrastdata/datafusion` `lakeserve` and
`contrastdata/arrow-rs` `lakeserve`. Lakeserve's `Cargo.toml` pins a commit of each fork, so a
change to a fork reaches Lakeserve through a pull request that moves the pin. The checks
themselves are Lakeserve's: `ci/check.sh`, and `ci/check-fork.sh` and `ci/check-arrow.sh`, which
check Lakeserve against a fork's new head through `ci/local-forks.toml`.

The control host keeps the three repositories, and this one for the nightly run, and checks every
branch head pushed to it on the build host:

1. Push a branch to the control host: `git push <control remote> HEAD:refs/heads/<topic>`.
2. `runner.sh` (run every two minutes by `ci.timer`) checks every new branch head on the build
   host, starting it if needed: `ci/check.sh` for a Lakeserve commit, `ci/check-fork.sh` for a
   DataFusion fork commit and `ci/check-arrow.sh` for an arrow-rs fork commit. The other
   repositories are at their main lines. Results: `/srv/ci/results/<repo>/<sha>.status` (`pass`,
   `fail`, `running`, `skipped`) and `.log`.
3. Once the branch passes, open its pull request on GitHub and squash-merge it there.

The control host's main lines follow GitHub's. It holds no GitHub credentials, so after merges a
machine that can read GitHub runs `control/sync-control.sh`, which fast-forwards them. `pre-receive`
rejects pushes to the main lines, and `merge.sh` fast-forwards one to a branch that passed.

Every night `nightly.sh` (run by `ci-nightly.timer`) runs this repository's `ci/nightly.sh` on the
build host against the head of Lakeserve's main. Results:
`/srv/ci/results/nightly/<date>-<sha>.{status,log}`. The control host keeps this repository in
`/srv/git/lakeserve-benchmarks.git`, cloned there once with `git clone --bare`.

## Hosts

The hosts are the `CI_` values of `internal.env`, which is not committed: `internal.env.example`
lists its keys. The control host runs the scripts of this directory from `/srv/ci`, with
`internal.env` and `internal-env.sh` installed beside them. To run `sync-control.sh` elsewhere,
put an `internal.env` beside it or set the `CI_` values in the environment, which override the
file.
