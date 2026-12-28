#!/usr/bin/env bash
# Optional comparison against the last physics revision before schema 4.
set -euo pipefail
cd "$(dirname "$0")/../../.."
rev=d5457ef0435ebcb8b95c219866152f59c13e71b3
backend=backends/physics-rapier
export CARGO_TARGET_DIR=$PWD/$backend/target/previous
mkdir -p "$CARGO_TARGET_DIR"
stage=$(mktemp -d "$CARGO_TARGET_DIR/src.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
git archive "$rev" "$backend" | tar -x -C "$stage"
cargo build --release --locked --manifest-path "$stage/$backend/Cargo.toml"
if [[ ${1:-} == --web ]]; then
  cargo build --release --locked --manifest-path "$stage/$backend/Cargo.toml" --target wasm32-unknown-unknown
fi
