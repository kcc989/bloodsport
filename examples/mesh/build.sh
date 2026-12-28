#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
mkdir -p target/mesh/web
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/assets packages/gfx "$stage/"
mkdir "$stage/demo"
cp examples/mesh/*.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "gfx", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build mesh_demo --target wasm32-unknown-unknown --emit cdylib -o "$root/target/mesh/web/mesh.wasm"
"$blood" build mesh_demo --emit cdylib --emit-header "$root/target/mesh/mesh.h" -o "$root/target/mesh/libmesh.so"
cd "$root"
python3 examples/mesh/cube.py > target/mesh/web/cube.glb
cp backends/gfx-web/mesh.{js,wgsl} examples/mesh/{index.html,app.js} vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} target/mesh/web/
cd target/mesh
clang -std=c17 -Wall -I. "$root/examples/mesh/check.c" -L. -lmesh -o check
LD_LIBRARY_PATH="$PWD${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ./check
