#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
python3 scripts/sdk.py --with-hosts "$work/source.tar.gz"
python3 scripts/sdk.py --install "$work/sdk" --package physics --package character "$work/source.tar.gz"
mkdir "$work/app"
cp examples/physics/quickstart/demo.blood.in "$work/app/demo.blood"
cp examples/physics/quickstart/package.blood.in "$work/app/package.blood"
cp examples/physics/quickstart/replay.py "$work/"
cd "$work"
echo 'Workspace { members: ["app","sdk/packages/physics","sdk/packages/physics/character"] }' >workspace.blood
export CARGO_TARGET_DIR="$work/target"
manifest=sdk/backends/physics-rapier/Cargo.toml
cargo build --release --locked --manifest-path "$manifest"
mkdir -p sdk/packages/physics/native
cp target/release/libbloodsport_rapier.a sdk/packages/physics/native/
blood check
blood build workshop --emit cdylib -o workshop.so
if [[ ${1:-} == --web ]]; then
    cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
    cp target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm solver.wasm
    sed -i 's/ffi: Ffi {/ffi: Ffi { common: Link { ld_flags: ["--allow-undefined","--export-memory"] },/' app/package.blood
    blood build workshop --target wasm32-unknown-unknown --emit cdylib -o workshop.wasm
fi
python3 replay.py "$@"
