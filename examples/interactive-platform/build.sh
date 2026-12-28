#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
root=$PWD
out=$root/target/interactive-platform
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$out/cargo}"
cargo build --locked --release --target wasm32-unknown-unknown --manifest-path backends/physics-rapier/Cargo.toml
mkdir -p "$out"/{web,packages,app}
for package in gfx input physics; do
    mkdir -p "$out/packages/$package"
    cp packages/"$package"/*.blood "$out/packages/$package/"
done
cp examples/interactive-platform/package.web "$out/app/package.blood"
cp examples/interactive-platform/scene.blood "$out/app/"
cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$out/web/solver.wasm"
cp backends/platform-web/host.js backends/gfx-web/triangle.js examples/interactive-platform/index.html "$out/web/"
cp vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md,src/linux/geometry.wgsl.inc} "$out/web/"
cd "$out"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/gfx", "packages/input", "packages/physics", "app"] }' > workspace.blood
blood check
blood build launch --target wasm32-unknown-unknown --emit cdylib -o web/scene.wasm
