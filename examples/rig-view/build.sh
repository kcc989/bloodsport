#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
out=$root/target/rig-view
if [[ ${1:-} == --metal ]]; then out=$root/target/rig-view-metal; fi
mkdir -p "$out"/web
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/{assets,gfx,animation} "$stage/"
mkdir "$stage/demo"
cp examples/rig-view/*.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core","assets","animation","gfx","demo"] }' > workspace.blood
"$blood" check
"$blood" test
if [[ ${1:-} == --metal ]]; then
  "$blood" build rig_view --target macos-arm64 --emit cdylib --emit-header "$out/rig.h" -o "$out/librig.dylib"
else
  "$blood" build rig_view --target wasm32-unknown-unknown --emit cdylib -o "$out/web/rig.wasm"
  "$blood" build rig_view --emit cdylib --emit-header "$out/rig.h" -o "$out/librig.so"
fi
cd "$root"
python3 examples/rig-view/fixture.py > "$out/web/robot.glb"
python3 examples/skin/fixture.py "$out/web/shell.glb"
cp examples/rig-view/{index.html,app.js,compact.html,compact.js,dense.js} backends/gfx-web/lit.{js,wgsl} vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/web/"
