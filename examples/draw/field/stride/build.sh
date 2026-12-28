#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
out=$root/target/stride
mkdir -p "$out/web"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 backends/bloodshot-core/verify.py
python3 examples/rig-view/knight.py
cp target/rig-view/web/knight.glb "$out/web/"
cp -R backends/bloodshot-core packages/{gfx,animation,assets} "$stage/"
mkdir "$stage/field"
cp examples/draw/field/*.blood "$stage/field/"
cp -R examples/draw/field/stride "$stage/"
echo 'Workspace {toolchain:"0.0.25",members:["bloodshot-core","gfx","assets","animation","field","stride"]}' >"$stage/workspace.blood"
(cd "$stage" && blood check && blood test &&
 blood build stride --target wasm32-unknown-unknown --emit cdylib -o "$out/web/stride.wasm" &&
 blood build stride --emit cdylib --emit-header "$out/stride.h" -o "$out/libstride.so")
cp examples/draw/field/stride/{*.wgsl,app.js,index.html} examples/draw/field/encode.wgsl packages/gfx/{motion,motion_skin,temporal,shadow}.wgsl backends/gfx-web/{commands,readback}.js "$out/web/"
