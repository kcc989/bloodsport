#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=$PWD/backends/physics-rapier/target
manifest=backends/physics-rapier/Cargo.toml
export CARGO_TARGET_DIR=$target
cargo build --release --locked --manifest-path "$manifest"
stage=$(mktemp -d "$target/long.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
demo=examples/physics/endurance
mkdir -p "$stage/$demo" "$stage/packages/physics/native" "$target/endurance"
cp packages/physics/*.blood "$stage/packages/physics/"
cp "$target/release/libbloodsport_rapier.a" "$stage/packages/physics/native/"
cp "$demo"/*.blood "$stage/$demo/"
echo 'Workspace { members: ["packages/physics","examples/physics/endurance"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood build endurance --emit cdylib -o "$target/endurance/long.so")
if [[ ${1:-} == --web ]]; then
  cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
  cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$target/endurance/solver.wasm"
  cp "$demo/clock.web" "$stage/$demo/clock.blood"
  sed -i "s/{ physics.Solver }/{ physics.Solver, Clock }/g" "$stage/$demo/run.blood" "$stage/$demo/activation.blood"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' "$stage/$demo/package.blood"
  (cd "$stage" && blood build endurance --target wasm32-unknown-unknown --emit cdylib -o "$target/endurance/long.wasm")
fi
