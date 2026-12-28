#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use wgpu-native 29 release prefix}")
cd target/field
clang -std=c23 -O2 -Wall --embed-dir="$root/examples/draw/field" -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/draw/field/native.c" -L. -lfield -L"$wgpu/lib" -lwgpu_native -o native
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec ./native
