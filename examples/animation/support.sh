#!/usr/bin/env bash
# Optional native application combining the animation, asset and character packages.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$root/backends/physics-rapier/target}
cargo build --offline --release --locked --manifest-path backends/physics-rapier/Cargo.toml
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/{assets,animation,physics} backends/bloodshot-core "$stage/"
mkdir -p "$stage/app" "$stage/physics/native"
cp "$CARGO_TARGET_DIR/release/libbloodsport_rapier.a" "$stage/physics/native/"
cp examples/animation/support.blood.in "$stage/app/main.blood"
cp target/assets/{CesiumMan,RiggedFigure}.glb "$stage/"
cd "$stage"
grep -E '  (CesiumMan|RiggedFigure)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -
echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","physics","physics/character","app"]}' >workspace.blood
echo 'Package { name:"motion_demo",entry:"motion_demo.main",caps:[.Fs,.Stdio],
 deps:[Dep {name:"physics",allow_ffi:true},Dep {name:"character",allow_ffi:true},Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' >app/package.blood
"$blood" check
"$blood" test
"$blood" build motion_demo.main -o move
./move
