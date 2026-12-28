#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$root/backends/physics-rapier/target}
cargo build --offline --release --locked --manifest-path backends/physics-rapier/Cargo.toml
cargo build --offline --release --locked --target wasm32-unknown-unknown --manifest-path backends/physics-rapier/Cargo.toml
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/{assets,animation,physics,gfx} backends/bloodshot-core "$stage/"
mkdir -p "$stage/app" "$stage/physics/native" "$stage/web"
cp "$CARGO_TARGET_DIR/release/libbloodsport_rapier.a" "$stage/physics/native/"
cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$stage/web/solver.wasm"
cp examples/animation/lock/trace.blood.in "$stage/app/trace.blood"
cp examples/animation/lock/terrain.blood.in "$stage/app/terrain.blood"
cp examples/skin/frame.blood "$stage/app/"
cp backends/gfx-web/mesh.{js,wgsl} target/assets/{CesiumMan,RiggedFigure}.glb "$stage/web/"
cd "$stage"
(cd web && grep -E '  (CesiumMan|RiggedFigure)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -)
echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","gfx","physics","physics/character","app"]}' >workspace.blood
echo 'Package { name:"skin_demo",ffi:Ffi {symbols:["lock_trace"]},
 deps:[Dep {name:"physics",allow_ffi:true},Dep {name:"character",allow_ffi:true},Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"},Dep {name:"gfx"}] }' >app/package.blood
"$blood" check
"$blood" test
"$blood" build skin_demo --emit cdylib -o lock.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--allow-undefined","--export-memory"]},symbols/' app/package.blood
"$blood" build skin_demo --target wasm32-unknown-unknown --emit cdylib -o web/lock.wasm
cp "$root"/examples/animation/lock/{compare.js,index.html} web/
python3 "$root/examples/animation/lock/check.py" "$root/target/animation-lock"
