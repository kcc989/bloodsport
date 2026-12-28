#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
wgpu=$(realpath "${WGPU_HOME:?Set WGPU_HOME to the extracted wgpu-native 29 prefix}")
cd target/rig-view
clang -O2 -std=c23 -Wall --embed-dir="$root/backends/gfx-web" -I. \
    -I"$root/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$root/backends/gfx-wgpu" \
    "$root/examples/rig-view/native.c" -L. -L"$wgpu/lib" -lrig -lwgpu_native -o native
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
./native "$@"
