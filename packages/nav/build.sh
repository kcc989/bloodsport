#!/bin/sh
set -eu
cd "$(dirname "$0")"
rev=6dc1667f580357e8a2154c28b7867bea7e8ad3a7
src=${RECAST_SOURCE:-"$PWD/.build/recast"}
mkdir -p .build lib
if [ ! -d "$src" ]; then
    git clone --depth 1 --branch v1.6.0 https://github.com/recastnavigation/recastnavigation.git "$src"
fi
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
test -z "$(git -C "$src" status --porcelain -- Detour Recast DetourCrowd)"
root=$PWD
cd .build
"${CXX:-c++}" -std=c++17 -O2 -fPIC \
    -I"$src/Detour/Include" -I"$src/Recast/Include" -I"$src/DetourCrowd/Include" \
    -c "$root/detour.cpp" "$root/avoidance.cpp" \
    "$src/DetourCrowd/Source/DetourObstacleAvoidance.cpp" \
    "$src/DetourCrowd/Source/DetourPathCorridor.cpp" \
    "$src"/Detour/Source/*.cpp "$src"/Recast/Source/*.cpp
ar rcs ../lib/libbs_detour.a detour.o avoidance.o Detour*.o Recast*.o
