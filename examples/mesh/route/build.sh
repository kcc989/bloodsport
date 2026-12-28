#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
demo=examples/mesh/route
out=$root/target/route
mkdir -p "$out/web"
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
packages/nav/build.sh
c++ -O2 "$demo/path.cpp" packages/nav/lib/libbs_detour.a -o "$out/path"
"$out/path" > "$out/web/path.bin"
python3 examples/mesh/cube.py > "$out/web/cube.glb"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/{assets,gfx} "$stage/"
mkdir "$stage/demo"
cp "$demo"/*.blood examples/mesh/{main,exports}.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "gfx", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build mesh_demo --target wasm32-unknown-unknown --emit cdylib -o "$out/web/map.wasm"
"$blood" build mesh_demo --emit cdylib --emit-header "$out/map.h" -o "$out/libmap.so"
cd "$root"
cp backends/gfx-web/list.{js,wgsl} "$demo"/{app.js,index.html} vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/web/"
