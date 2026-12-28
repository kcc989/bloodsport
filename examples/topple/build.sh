#!/usr/bin/env bash
# Build the browser game into target/topple/web.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH:$HOME/.cargo/bin"
command -v cargo >/dev/null || { echo "Install Rust from https://rustup.rs, then run this script again." >&2; exit 1; }
root=$PWD
out=$root/target/topple/web
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/backends/physics-rapier/target}"
cargo build --release --locked --target wasm32-unknown-unknown --manifest-path backends/physics-rapier/Cargo.toml
mkdir -p "$out"
cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$out/solver.wasm"
source examples/topple/stage.sh
(cd "$stage" && blood check && blood build topple --target wasm32-unknown-unknown --emit cdylib -o "$out/topple.wasm")
cp examples/topple/{index.html,app.js} backends/gfx-web/lit.{js,wgsl} backends/platform-web/host.js \
    backends/audio-web/output.mjs vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/"
