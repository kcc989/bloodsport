#!/usr/bin/env bash
# Optional native application combining the animation, asset and character packages.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/{assets,animation,bbox3d,physics} backends/bloodshot-core "$stage/"
mkdir -p "$stage/app"
cp examples/animation/support.blood.in "$stage/app/main.blood"
cp target/assets/{CesiumMan,RiggedFigure}.glb "$stage/"
cd "$stage"
grep -E '  (CesiumMan|RiggedFigure)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -
echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","bbox3d","physics","physics/character","app"]}' >workspace.blood
echo 'Package { name:"motion_demo",entry:"motion_demo.main",caps:[.Fs,.Stdio,.Scheduler],
 deps:[Dep {name:"physics",caps:[.Scheduler]},Dep {name:"character",caps:[.Scheduler]},Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' >app/package.blood
"$blood" check
"$blood" test
"$blood" build motion_demo.main -o move
./move
