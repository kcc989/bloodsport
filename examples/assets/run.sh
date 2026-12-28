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
cp -R backends/bloodshot-core packages/assets "$stage/"
mkdir "$stage/demo"
cp examples/assets/main.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "demo"] }' > workspace.blood
echo 'Package { name:"asset_demo", entry:"asset_demo.main", caps:[.Fs,.Stdio], deps:[Dep {name:"assets"},Dep {name:"bloodshot"}] }' > demo/package.blood
"$blood" check
"$blood" test
"$blood" build asset_demo.main -o inspect
for path in BoxTextured/glTF/{BoxTextured.gltf,BoxTextured0.bin,CesiumLogoFlat.png} \
    BoxTextured/glTF-Binary/BoxTextured.glb BoxVertexColors/glTF-Binary/BoxVertexColors.glb \
    SimpleSparseAccessor/glTF/SimpleSparseAccessor.{gltf,bin}; do
    name=${path##*/}
    if [[ -f "$root/target/assets/$name" ]]; then
        cp "$root/target/assets/$name" .
    else
        curl --fail --silent --show-error --location --max-filesize 1048576 \
          "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/$path" -o "$name"
    fi
done
sha256sum -c "$root/examples/assets/samples.sha256"
python3 "$root/examples/assets/variants.py"
./inspect
