#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=$PWD/backends/physics-rapier/target
manifest=backends/physics-rapier/Cargo.toml
export CARGO_TARGET_DIR=$target
cargo build --release --locked --manifest-path "$manifest"
stage=$(mktemp -d "$target/recovery.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
demo=examples/physics/recovery
mkdir -p "$stage/$demo" "$stage/packages/physics/native" "$target/recovery"
cp packages/physics/*.blood "$stage/packages/physics/"
cp "$target/release/libbloodsport_rapier.a" "$stage/packages/physics/native/"
cp "$demo"/*.blood "$stage/$demo/"
echo 'Workspace { members: ["packages/physics","examples/physics/recovery"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood build recovery --emit cdylib -o "$target/recovery/recovery.so")
if [[ ${1:-} == --web ]]; then
  cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
  cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$target/recovery/solver.wasm"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' "$stage/$demo/package.blood"
  (cd "$stage" && blood build recovery --target wasm32-unknown-unknown --emit cdylib -o "$target/recovery/recovery.wasm")
fi
