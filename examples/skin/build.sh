#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
mkdir -p target/skin/web
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/animation packages/assets packages/gfx "$stage/"
mkdir "$stage/demo"
cp examples/skin/*.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "animation", "assets", "gfx", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build skin_demo --target wasm32-unknown-unknown --emit cdylib -o "$root/target/skin/web/skin.wasm"
"$blood" build skin_demo --emit cdylib --emit-header "$root/target/skin/skin.h" -o "$root/target/skin/libskin.so"
cd "$root"
python3 examples/skin/fixture.py target/skin/web/coil.glb
cp backends/gfx-web/mesh.{js,wgsl} examples/skin/{index.html,app.js,parity.js,parity.wgsl} vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} target/skin/web/
cd target/skin
clang -std=c17 -Wall -I. "$root/examples/skin/check.c" -L. -lskin -lm -o check
LD_LIBRARY_PATH="$PWD${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ./check
