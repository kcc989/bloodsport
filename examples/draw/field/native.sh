#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use wgpu-native 29 release prefix}")
cd target/field
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
apps=(native tiles graph press canopy)
extra=()
args=()
if [[ ${1:-} == --canopy ]]; then args=(--canopy); fi
if [[ ${1:-} == --window || ${1:-} == --canopy ]]; then
  platform=$root/backends/platform-native
  apps=(window)
  extra=(-I"$platform" "$platform/window.c" -lSDL2)
fi
for app in "${apps[@]}"; do
  clang -std=c23 -O2 -Wall --embed-dir="$root/packages/gfx" --embed-dir="$root/examples/draw/field" -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/draw/field/$app.c" "${extra[@]}" -L. -lfield -L"$wgpu/lib" -lwgpu_native -o "$app"
  "./$app" "${args[@]}"
done
