#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$root/target/interactive-platform/native
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/target/interactive-platform/cargo}"
cargo build --locked --release --manifest-path backends/physics-rapier/Cargo.toml
mkdir -p "$out"/{packages/physics/native,app}
for package in gfx input physics; do
    mkdir -p "$out/packages/$package"
    cp packages/"$package"/*.blood "$out/packages/$package/"
done
cp "$CARGO_TARGET_DIR/release/libbloodsport_rapier.a" "$out/packages/physics/native/"
example=$root/examples/interactive-platform
sed '/common: Link/d' "$example/package.web" > "$out/app/package.blood"
cp "$example/scene.blood" "$out/app/"
cd "$out"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/gfx", "packages/input", "packages/physics", "app"] }' > workspace.blood
blood check
blood build launch --emit cdylib --emit-header scene.h -o libscene.so
if [[ ${1:-} == --library ]]; then exit 0; fi
: "${WGPU_HOME:?Set WGPU_HOME to an absolute wgpu-native 29.0.1.1 prefix}"
shader=$root/vendor/bloodshot/src/linux
platform=$root/backends/platform-native
clang -std=c23 -Wall -Wextra -Werror --embed-dir="$shader" -I. -I"$shader" -I"$platform" \
    -I"$WGPU_HOME/include" -I"$root/backends/gfx-wgpu" "$example/native.c" "$platform/window.c" \
    -L. -L"$WGPU_HOME/lib" -lscene -lwgpu_native -lSDL2 -o launch
if [[ ${1:-} == --build ]]; then exit 0; fi
export LD_LIBRARY_PATH="$out:$WGPU_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec ./launch "$@"
