#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
: "${WASI_SDK_PATH:?Set WASI_SDK_PATH to the absolute WASI SDK 25 installation path}"
src=${RECAST_SOURCE:-"$PWD/packages/nav/.build/recast"}
test "$(git -C "$src" rev-parse HEAD)" = 6dc1667f580357e8a2154c28b7867bea7e8ad3a7
test -z "$(git -C "$src" status --porcelain -- Detour DetourCrowd)"
mkdir -p target
"$WASI_SDK_PATH/bin/clang++" -O2 -DNDEBUG -std=c++17 -mexec-model=reactor \
    -Wl,--export=bs_detour_avoid -Wl,--export=malloc -Wl,--export=free \
    -I"$src/Detour/Include" -I"$src/DetourCrowd/Include" packages/nav/avoidance.cpp \
    "$src/Detour/Source/DetourAlloc.cpp" "$src/Detour/Source/DetourCommon.cpp" \
    "$src/DetourCrowd/Source/DetourObstacleAvoidance.cpp" -o target/avoid.wasm
