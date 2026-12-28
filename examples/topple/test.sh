#!/usr/bin/env bash
# Test the game rules with the native solver. Linux only.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH:$HOME/.cargo/bin"
command -v cargo >/dev/null || { echo "Install Rust from https://rustup.rs, then run this script again." >&2; exit 1; }
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/backends/physics-rapier/target}"
cargo build --release --locked --manifest-path backends/physics-rapier/Cargo.toml
source examples/topple/stage.sh
mkdir "$stage/physics/native"
cp "$CARGO_TARGET_DIR/release/libbloodsport_rapier.a" "$stage/physics/native/"
grep -v ld_flags examples/topple/package.web > "$stage/app/package.blood"
cd "$stage" && blood test app "$@"
