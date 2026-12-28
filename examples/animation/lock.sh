#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/{assets,animation,bbox3d,physics,gfx} backends/bloodshot-core "$stage/"
mkdir -p "$stage/app" "$stage/web"
cp examples/animation/lock/trace.blood.in "$stage/app/trace.blood"
cp examples/animation/lock/terrain.blood.in "$stage/app/terrain.blood"
cp examples/skin/frame.blood "$stage/app/"
cp backends/gfx-web/mesh.{js,wgsl} target/assets/{CesiumMan,RiggedFigure}.glb "$stage/web/"
cd "$stage"
(cd web && grep -E '  (CesiumMan|RiggedFigure)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -)
echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","gfx","bbox3d","physics","physics/character","app"]}' >workspace.blood
echo 'Package { name:"skin_demo",caps:[.Scheduler],test_caps:[.Scheduler],ffi:Ffi {symbols:["lock_trace"]},
 deps:[Dep {name:"physics",caps:[.Scheduler]},Dep {name:"character",caps:[.Scheduler]},Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"},Dep {name:"gfx"}] }' >app/package.blood
"$blood" check
"$blood" test
"$blood" build skin_demo --emit cdylib -o lock.so
"$blood" build skin_demo --target wasm32-unknown-unknown --emit cdylib -o web/lock.wasm
cp "$root"/examples/animation/lock/{compare.js,index.html} web/
python3 "$root/examples/animation/lock/check.py" "$root/target/animation-lock"
