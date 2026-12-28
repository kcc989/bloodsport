#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
demo=$root/examples/mesh/route
cd target/route
if [[ ${1:-} == --window ]]; then
  # The window is still a C program.
  platform=$root/backends/platform-native
  clang -std=c23 -O2 -Wall --embed-dir="$root/backends/gfx-web" -I. -I"$wgpu/include" \
    -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" -I"$platform" \
    "$demo/window.c" "$platform/window.c" -lSDL2 -L. -lmap -L"$wgpu/lib" -lwgpu_native -o window
  export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  exec ./window
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/route"
cp "$root/examples/mesh/main.blood" "$stage/route/mesh.blood"
cp "$demo"/{scene,shapes,path}.blood "$demo"/native/*.blood "$stage/route/"
export PATH="$root/.tools/blood:$PATH"
bash "$root/backends/gfx-native/build.sh" "$PWD/native" mesh_demo.main \
  "$root"/packages/{assets,gfx,nav,bnav} "$root/backends/bloodshot-core" "$stage/route"
./native
