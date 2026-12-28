#!/usr/bin/env bash
# Run from the disposable Blood build directory after emitting libpreview.a.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
sdk=${1:-$root}
platform=$sdk/backends/platform-native
wgpu=${WGPU_HOME:?Use an extracted wgpu-native 29 release prefix}
clang -std=c23 -O2 -Wall -pthread --embed-dir="$sdk/backends/gfx-web" -I. \
    -I"$sdk/vendor/bloodshot/src/linux" -I"$sdk/backends/gfx-wgpu" \
    -I"$wgpu/include" -I"$platform" "$root/examples/platform-cooked/native/window.c" \
    "$platform/window.c" "$platform/files.c" libpreview.a -lSDL2 -lm \
    -L"$wgpu/lib" -lwgpu_native -o viewer
