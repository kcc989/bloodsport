#!/usr/bin/env bash
# Stage a consumer workspace without registering optional dependencies in the base SDK.
set -euo pipefail
cd "$(dirname "$0")/../../.."
target="$PWD/backends/physics-rapier/target"
export CARGO_TARGET_DIR="$target"
manifest=backends/physics-rapier/Cargo.toml
cargo build --locked --release --manifest-path "$manifest"
stage=$(mktemp -d "$target/character.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage"/{examples/physics,packages/physics/native,backends}
cp packages/physics/*.blood "$stage/packages/physics/"
cp "$target/release/libbloodsport_rapier.a" "$stage/packages/physics/native/"
cp -R packages/physics/character "$stage/packages/physics/"
cp -R examples/physics/character "$stage/examples/physics/"
cp -R backends/bloodshot-core "$stage/backends/"
cp -R packages/animation "$stage/packages/"
echo 'Workspace { members: ["packages/physics","packages/physics/character","examples/physics/character","packages/animation","backends/bloodshot-core"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test packages/physics/character
  blood run motion_demo.main
  blood build motion_demo --emit cdylib -o motion.so
)
if [[ ${1:-} == --web ]]; then
  cargo build --locked --release --target wasm32-unknown-unknown --manifest-path "$manifest"
  mkdir -p "$stage/web"
  cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$stage/web/solver.wasm"
  cd "$stage"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' examples/physics/character/package.blood
  blood build motion_demo --target wasm32-unknown-unknown --emit cdylib -o web/motion.wasm
  python3 examples/physics/character/compare.py
fi
