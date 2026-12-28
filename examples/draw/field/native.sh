#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use wgpu-native 29 release prefix}")
cd target/field
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
for app in native tiles graph press; do
  clang -std=c23 -O2 -Wall --embed-dir="$root/examples/draw/field" -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/draw/field/$app.c" -L. -lfield -L"$wgpu/lib" -lwgpu_native -o "$app"
  "./$app"
done
