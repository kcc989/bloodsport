#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
out=$root/target/draw
shader=$root/vendor/bloodshot/src/linux
mkdir -p "$out"/{web,packages/gfx,examples/draw}
cp packages/gfx/*.blood "$out/packages/gfx/"
cp examples/draw/*.blood "$out/examples/draw/"
cd "$out"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/gfx", "examples/draw"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build draw --target wasm32-unknown-unknown --emit cdylib -o web/draw.wasm
cp "$root/examples/draw/index.html" "$root/backends/gfx-web/triangle.js" "$shader/geometry.wgsl.inc" web/
cp "$root/vendor/bloodshot/"{LICENSE,THIRD-PARTY-NOTICES.md} web/
if [[ -n ${WGPU_HOME:-} ]]; then
  "$blood" build draw --emit cdylib --emit-header draw.h -o libdraw.so
  clang -std=c23 -Wall --embed-dir="$shader" -I. -I"$shader" -I"$WGPU_HOME/include" \
    -I"$root/backends/gfx-wgpu" "$root/examples/draw/capture.c" \
    -L. -L"$WGPU_HOME/lib" -ldraw -lwgpu_native -o capture
  LD_LIBRARY_PATH="$out:$WGPU_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ./capture
fi
