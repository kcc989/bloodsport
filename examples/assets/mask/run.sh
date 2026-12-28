#!/usr/bin/env bash
set -euo pipefail
root=$1
wgpu=$2
demo=$root/examples/assets/mask
files=(CompareAlphaCoverage.gltf CompareAlphaCoverage.bin FurBaseColorAlpha.png)
if [[ ${3:-} == --blend ]]; then files+=(FurNormal.png FurEmissive.jpg FurORM.jpg); fi
for file in "${files[@]}"; do
    if [[ -f "$root/target/assets/mask/$file" ]]; then
        cp "$root/target/assets/mask/$file" .
    else
        curl -fsSL --max-filesize 2097152 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CompareAlphaCoverage/glTF/$file" -o "$file"
    fi
done
sha256sum -c "$demo/samples.sha256"
if [[ ${3:-} == --blend ]]; then
    demo=$root/examples/assets/blend
    sha256sum -c "$demo/textures.sha256"
    cp CompareAlphaCoverage.bin "$demo"/{blend.js,card.wgsl,solid.wgsl,over.wgsl} web/
    cat "$root/backends/gfx-web/lit.wgsl" "$demo/card.wgsl" > web/card.wgsl
    mkdir -p "$root/target"
    python3 -u "$demo/check.py" "$root/target/blend.png"
    python3 -u "$demo/check.py" "$root/target/lit-blend.png" --lit
    python3 -u "$demo/check.py" "$root/target/mapped-blend.png" --mapped
    for lod in 3 4; do
        python3 -u "$demo/check.py" "$root/target/filtered-$lod.png" --lod "$lod"
    done
    exit
fi
clang -std=c23 -O2 -fPIC -shared --embed-dir="$root/backends/gfx-web" \
    -I"$root/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$root/backends/gfx-wgpu" \
    "$demo/draw.c" -L"$wgpu/lib" -lwgpu_native -o mask.so
cp CompareAlphaCoverage.bin "$root"/backends/gfx-web/lit.{js,wgsl} "$demo/mask.js" web/
mkdir -p "$root/target"
python3 -u "$demo/check.py" "$root/target/cutout.png"
