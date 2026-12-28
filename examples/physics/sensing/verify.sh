#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target="$PWD/backends/physics-rapier/target"
export CARGO_TARGET_DIR="$target"
manifest=backends/physics-rapier/Cargo.toml
cargo build --locked --release --manifest-path "$manifest"
stage=$(mktemp -d "$target/sensing.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage"/{examples/physics,packages/physics/native,extras}
cp packages/physics/*.blood "$stage/packages/physics/"
cp "$target/release/libbloodsport_rapier.a" "$stage/packages/physics/native/"
cp -R packages/physics/sensing "$stage/packages/physics/"
cp -R examples/physics/sensing "$stage/examples/physics/"
cp -R extras/action "$stage/extras/"
echo 'Workspace { members: ["packages/physics","packages/physics/sensing","extras/action","examples/physics/sensing"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test packages/physics/sensing
  blood run scan_demo.main
  blood build scan_demo --emit cdylib -o scan.so
)
if [[ ${1:-} == --web ]]; then
  cargo build --locked --release --target wasm32-unknown-unknown --manifest-path "$manifest"
  mkdir -p "$stage/web"
  cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$stage/web/solver.wasm"
  cp examples/physics/sensing/index.html "$stage/web/"
  cd "$stage"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' examples/physics/sensing/package.blood
  blood build scan_demo --target wasm32-unknown-unknown --emit cdylib -o web/scan.wasm
fi
cd "$stage"
python3 examples/physics/sensing/compare.py
if [[ ${1:-} == --web ]]; then
  mkdir -p "$target/sensing"
  cp web/* "$target/sensing/"
  echo "Serve $target/sensing over HTTP"
fi
