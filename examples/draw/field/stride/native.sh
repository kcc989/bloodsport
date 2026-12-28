#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
cd target/stride
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
clang -std=c23 -O2 -Wall --embed-dir=web -I. -I"$wgpu/include" \
  -I"$root/vendor/bloodshot/src/linux" -I"$root/backends/gfx-wgpu" \
  "$root/examples/draw/field/stride/native.c" -L. -lstride -L"$wgpu/lib" -lwgpu_native -o stride
./stride
./stride --gpu
