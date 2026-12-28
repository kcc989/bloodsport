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
cp -R packages/physics/rig "$stage/packages/physics/"
cp -R examples/physics/character "$stage/examples/physics/"
cp -R backends/bloodshot-core "$stage/backends/"
cp -R packages/animation "$stage/packages/"
echo 'Workspace { members: ["packages/physics","packages/physics/character","packages/physics/rig","examples/physics/character","packages/animation","backends/bloodshot-core"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test packages/physics/character
  blood test packages/physics/rig
  blood run motion_demo.main
  blood build motion_demo --emit cdylib -o motion.so
)
out="$target/locomotion"
mkdir -p "$out"
cp "$stage/motion.so" examples/physics/character/{lab,impact,corner,endurance,handoff}.py "$out/"
python3 "$out/lab.py" "$stage/trace.json"
python3 "$out/impact.py" "$stage/impact.json"
python3 "$out/corner.py" "$stage/corner.json"
python3 "$out/endurance.py"
python3 "$out/handoff.py"
printf '0\n120 0 0 8 1\nquit\n' | python3 "$out/lab.py" | grep 'wall True'
if [[ ${1:-} == --web ]]; then
  cargo build --locked --release --target wasm32-unknown-unknown --manifest-path "$manifest"
  mkdir -p "$stage/web"
  cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$stage/web/solver.wasm"
  cp "$stage/trace.json" "$stage/impact.json" "$stage/corner.json" examples/physics/character/{index,impact,corner,handoff}.html "$stage/web/"
  cd "$stage"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' examples/physics/character/package.blood
  blood build motion_demo --target wasm32-unknown-unknown --emit cdylib -o web/motion.wasm
  python3 examples/physics/character/compare.py
  mkdir -p "$out/web"
  cp web/* "$out/web/"
  echo "Serve $out/web over HTTP"
fi
