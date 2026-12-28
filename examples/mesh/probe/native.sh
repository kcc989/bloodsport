#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
cd target/probe
app=native
extra=()
if [[ ${1:-} == --window ]]; then
  app=window
  platform=$root/backends/platform-native
  extra=(-I"$platform" "$platform/window.c" -lSDL2)
fi
clang --embed-dir="$root/examples/mesh/probe" -std=c23 -O2 -Wall --embed-dir="$root/backends/gfx-web" -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/mesh/probe/$app.c" "${extra[@]}" -L. -llab -L"$wgpu/lib" -lwgpu_native -o "$app"
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "./$app"
