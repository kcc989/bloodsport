#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/{assets,animation} backends/bloodshot-core "$stage/"
src=$root/examples/animation/morph
mkdir "$stage/app" "$stage/web"
cp "$src/app.blood.in" "$stage/app/app.blood"
cp "$src/cache.blood.in" "$stage/app/cache.blood"
cp target/assets/{AnimatedMorphCube,MorphPrimitivesTest}.glb "$stage/web/"
cp backends/gfx-web/mesh.{js,wgsl} "$src"/{check.js,morph.wgsl,index.html} "$stage/web/"
cd "$stage"
(cd web && sha256sum -c "$src/samples.sha256")
echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","app"]}' >workspace.blood
echo 'Package {name:"morph_view",ffi:Ffi {symbols:["deform","cook_record","frames","prepared","snapshot","restore","image"]},
 deps:[Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"}]}' >app/package.blood
"$blood" check
"$blood" test
"$blood" build morph_view --emit cdylib -o view.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build morph_view --target wasm32-unknown-unknown --emit cdylib -o web/view.wasm
python3 "$src/test.py" "$root/target/morph.png"
