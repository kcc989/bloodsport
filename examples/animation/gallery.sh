#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sdk=$root/scripts/sdk.py
src=$root/examples/animation/gallery
python3 "$sdk" "$tmp/sdk.tar.gz" --with-hosts
mkdir "$tmp/consumer"
cd "$tmp/consumer"
args=(--package assets --package animation --package gfx)
python3 "$sdk" ../sdk.tar.gz --install sdk "${args[@]}" > members.json
python3 "$sdk" ../sdk.tar.gz --audit sdk "${args[@]}"
mkdir app web
cp "$src/app.blood.in" app/app.blood
cp sdk/backends/gfx-web/mesh.{js,wgsl} "$src"/{index.html,gallery.js} web/
cp "$root"/target/assets/{CesiumMan,Fox,AnimatedMorphCube,MorphPrimitivesTest}.glb .
grep -E '  (CesiumMan|Fox)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -
sha256sum -c "$root/examples/animation/morph/samples.sha256"
python3 - <<'PY'
import json
members = ["app"]+json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
echo 'Package {name:"gallery",ffi:Ffi {symbols:["cook","sample","retain_clip","release_clip"]},
 deps:[Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"},Dep {name:"gfx"}]}' >app/package.blood
"$blood" check
"$blood" test
"$blood" build gallery --emit cdylib -o gallery.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build gallery --target wasm32-unknown-unknown --emit cdylib -o web/gallery.wasm
python3 "$src/run.py" "$root/target/gallery.png" "$@"
