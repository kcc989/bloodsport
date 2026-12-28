#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use wgpu-native 29 release prefix}")
cd target/probe
app=native
clang --embed-dir="$root/examples/mesh/probe" -std=c23 -O2 -Wall --embed-dir="$root/backends/gfx-web" -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/mesh/probe/$app.c"  -L. -llab -L"$wgpu/lib" -lwgpu_native -o "$app"
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "./$app"
