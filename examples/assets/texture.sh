#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/assets packages/gfx "$stage/"
mkdir "$stage/demo" "$stage/bridge"
cp examples/assets/texture/bridge.blood "$stage/bridge/"
cp examples/assets/texture/main.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "gfx", "demo", "bridge"] }' > workspace.blood
echo 'Package { name:"texture_demo", entry:"texture_demo.main", caps:[.Fs,.Stdio], deps:[Dep {name:"gfx"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' > demo/package.blood
echo 'Package { name:"texture_bridge", deps:[Dep {name:"assets"},Dep {name:"bloodshot"}], ffi:Ffi {symbols:["verify_bmas","mip_upload"]} }' > bridge/package.blood
"$blood" check
"$blood" test
"$blood" build texture_demo.main -o inspect
PYTHONPATH="$stage/assets" python3 "$root/examples/assets/texture/check.py"
python3 assets/cook_texture.py alpha.png png
python3 assets/cook_texture.py white.jpg jpeg
./inspect
"$blood" build texture_bridge --target wasm32-unknown-unknown --emit cdylib -o reader.wasm
node "$root/examples/assets/texture/check.mjs"
if [[ ${1:-} == --box ]]; then
    cp "$root/target/assets/BoxTextured.glb" .
    grep '  BoxTextured.glb$' "$root/examples/assets/samples.sha256" | sha256sum -c -
    ./inspect
    python3 assets/cook_texture.py embedded.png box
    ./inspect
    node "$root/examples/assets/texture/check.mjs" --box
fi
