#!/usr/bin/env bash
# Build a single external consumer using only a committed physics source kit.
set -euo pipefail
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
kit="$stage/source.tar.gz"
python3 scripts/sdk.py --with-hosts "$kit"
python3 scripts/sdk.py --install "$stage/sdk" --package physics "$kit"
python3 scripts/sdk.py --audit "$stage/sdk" --package physics "$kit"
mkdir "$stage/app"
cp examples/physics/{recipe,stream}.blood "$stage/app/"
cp examples/physics/{recipe,stream}.py "$stage/"
cd "$stage"
echo 'Workspace { members: ["app","sdk/packages/physics"] }' >workspace.blood
cat >app/package.blood <<'PKG'
Package {
    name: "drop_demo"
    deps: [Dep { name: "physics", source: .Path { path: "../sdk/packages/physics" }, allow_ffi: true }]
    ffi: Ffi { symbols: ["chunk_trace","chunk_setup","chunk_steps","chunk_close","stream_trace","stream_cycle","recipe_write","recipe_load"] }
}
PKG
export CARGO_TARGET_DIR="$stage/target"
manifest=sdk/backends/physics-rapier/Cargo.toml
cargo build --release --locked --manifest-path "$manifest"
mkdir -p sdk/packages/physics/native
cp target/release/libbloodsport_rapier.a sdk/packages/physics/native/
blood check
blood build drop_demo --emit cdylib -o drop.so
if [[ ${1:-} == --web ]]; then
  cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
  cp target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm solver.wasm
  sed -i 's/ffi: Ffi {/ffi: Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] },/' app/package.blood
  blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o drop.wasm
fi
python3 recipe.py ./drop.so --stream "$@"
