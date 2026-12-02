#!/bin/bash
# build-lakeserve.sh LAKESERVE_SHA DATAFUSION_SHA ARROW_SHA [OUT]: builds the Lakeserve binary the way the published
# builds were made (records 2026-11-29 candidate ladder and 2026-11-30 main refresh): a source tarball of each exact
# commit (equivalent to `git archive`) unpacked side by side as lakeserve/, datafusion/ and arrow-rs/, as Cargo.toml's
# path dependencies expect, then `cargo build --locked --profile fast-release -p lakeserve` with Rust 1.99.0.
# The published builds ran on an m8gd.8xlarge (aarch64, Ubuntu 24.04) with the target dir on its instance store.
#
#   E1 (main, 2026-11-30):    4de1fb93cf4d6479614b8c5f640a1af194874fba 540b93a448b7eed0bb6f57ada47c0bd701e724d6 7d1954ae4e063c12ce189c8600d9df315e6a89b2
#   E2 candidate:             d096787403a1219972a4a71cbdc1dd05f3c86124 919bb6aee9460df866a77524707ad9234e3f7c5a 7d1954ae4e063c12ce189c8600d9df315e6a89b2
#   E2 main before the change: e93bfb877759d097da2a5b7d4b6f6ef04875f9f6 7473479b8c075b9ce8c0b378d31f4e580cc4ec98 7d1954ae4e063c12ce189c8600d9df315e6a89b2
#
# Sources: with SRC set, `git archive` from the checkouts $SRC/lakeserve, $SRC/datafusion and $SRC/arrow-rs; otherwise
# GitHub tarballs of contrastdata/{lakeserve,datafusion,arrow-rs} (GITHUB_TOKEN is sent when set; contrastdata/lakeserve
# is private until its public release). Needs build-essential, clang, lld, cmake, protobuf-compiler, pkg-config and curl.
# Prints the binary's sha256. Whether a rebuild reproduces the recorded sha256 byte for byte has not been tested.
set -euo pipefail
LS=${1:?usage: build-lakeserve.sh LAKESERVE_SHA DATAFUSION_SHA ARROW_SHA [OUT]} DF=${2:?DATAFUSION_SHA} AR=${3:?ARROW_SHA}
OUT=${4:-$PWD/lakeserve-${LS:0:12}}
RUST=1.99.0
W=$(mktemp -d "${TMPDIR:-/tmp}/lsbuild.XXXXXX")
fetch() { # repo sha dir
  mkdir -p "$W/$3"
  if [ -n "${SRC:-}" ]; then
    git -C "$SRC/$3" archive --format=tar "$2" | tar -x -C "$W/$3"
  else
    curl -fsSL ${GITHUB_TOKEN:+-H "Authorization: Bearer $GITHUB_TOKEN"} "https://api.github.com/repos/contrastdata/$1/tarball/$2" \
      | tar -xz -C "$W/$3" --strip-components=1
  fi
}
fetch lakeserve "$LS" lakeserve
fetch datafusion "$DF" datafusion
fetch arrow-rs "$AR" arrow-rs
command -v rustup >/dev/null || curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain $RUST
export PATH=$HOME/.cargo/bin:$PATH
rustup toolchain install $RUST --profile minimal >/dev/null
cd "$W/lakeserve"
CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$W/target} cargo +$RUST build --locked --profile fast-release -p lakeserve
install -m 755 "${CARGO_TARGET_DIR:-$W/target}/fast-release/lakeserve" "$OUT"
sha256sum "$OUT"
