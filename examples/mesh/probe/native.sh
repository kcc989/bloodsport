#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
demo=$root/examples/mesh/probe
cargo=$(realpath "${CARGO_TARGET_DIR:-target/probe/cargo}")
cd target/probe
if [[ ${1:-} == --window ]]; then
  # The window is still a C program.
  platform=$root/backends/platform-native
  clang -std=c23 -O2 -Wall --embed-dir="$demo" --embed-dir="$root/backends/gfx-web" -I. -I"$wgpu/include" \
    -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" -I"$platform" \
    "$demo/window.c" "$platform/window.c" -lSDL2 -L. -llab -L"$wgpu/lib" -lwgpu_native -o window
  export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  exec ./window
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/probe" "$stage/physics/native"
cp "$root/examples/mesh/main.blood" "$stage/probe/mesh.blood"
cp "$root/examples/mesh/route/shapes.blood" "$demo/probe.blood" "$demo"/native/*.blood "$stage/probe/"
cp "$root"/packages/physics/*.blood "$stage/physics/"
cp "$cargo/release/libbloodsport_rapier.a" "$stage/physics/native/"
export PATH="$root/.tools/blood:$PATH"
bash "$root/backends/gfx-native/build.sh" "$PWD/native" mesh_demo.main \
  "$root"/packages/{assets,gfx} "$root/backends/bloodshot-core" "$stage/physics" "$stage/probe"
./native
