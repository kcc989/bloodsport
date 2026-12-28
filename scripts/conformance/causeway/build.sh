#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
(cd sdk && sha256sum --quiet -c SHA256SUMS)
# Keep generated native libraries outside the audited kit.
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cp -R app workspace.blood sdk "$stage/"
target=$(realpath -m "${CARGO_TARGET_DIR:-$PWD/cargo}")
cargo build --manifest-path sdk/backends/physics-rapier/Cargo.toml --target-dir "$target" --locked --release
mkdir -p "$stage/sdk/packages/physics/native"
cp "$target/release/libbloodsport_rapier.a" "$stage/sdk/packages/physics/native/"
export RECAST_SOURCE="${RECAST_SOURCE:-$PWD/recast}"
sh "$stage/sdk/packages/nav/build.sh"
python3 check_hosts.py "$stage/sdk"
(cd "$stage" && blood check && blood test && blood build causeway --emit cdylib --emit-header causeway.h -o causeway.so)
cp "$stage"/causeway.{h,so} .
