#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk=$(cd "${RIG_SDK:-$root}" && pwd)
wgpu=$(realpath "${WGPU_HOME:?Set WGPU_HOME to the extracted wgpu-native 29 prefix}")
cd target/rig-view
mkdir -p {paint,frames,morph,cooked,studio,shell,robot,preview,knight,knight-low}-{gpu,cpu}-{512,1024}
app=native
extra=()
if [[ ${1:-} == --window ]]; then
  app=window
  shift
  platform=$sdk/backends/platform-native
  extra=(-I"$platform" "$platform/window.c" -lSDL2)
fi
clang -O2 -std=c23 -Wall --embed-dir="$sdk/backends/gfx-web" -I. \
    -I"$sdk/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$sdk/backends/gfx-wgpu" \
    "$root/examples/rig-view/$app.c" "${extra[@]}" -L. -L"$wgpu/lib" -lrig -lwgpu_native -o "$app"
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "./$app" "$@"
