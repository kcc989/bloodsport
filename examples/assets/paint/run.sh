#!/usr/bin/env bash
set -euo pipefail
root=$1
wgpu=$2
demo=$root/examples/assets/paint
for file in NormalTangentTest.gltf NormalTangentTest0.bin NormalTangentTest_{Normal,BaseColor,OcclusionRoughnessMetallic}.png; do
    if [[ -f "$root/target/assets/tangent/$file" ]]; then
        cp "$root/target/assets/tangent/$file" .
    elif [[ $file == NormalTangentTest_Normal.png && -f "$root/target/assets/$file" ]]; then
        cp "$root/target/assets/$file" .
    else
        curl -fsSL --max-filesize 4194304 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest/glTF/$file" -o "$file"
    fi
done
if [[ -f "$root/target/assets/tangent/CompareEmissiveStrength.glb" ]]; then
    cp "$root/target/assets/tangent/CompareEmissiveStrength.glb" .
else
    curl -fsSL --max-filesize 1048576 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/CompareEmissiveStrength/glTF-Binary/CompareEmissiveStrength.glb" -o CompareEmissiveStrength.glb
fi
sha256sum -c "$demo/samples.sha256"
clang -std=c23 -O2 -fPIC -shared --embed-dir="$root/backends/gfx-web" \
    -I"$root/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$root/backends/gfx-wgpu" \
    "$demo/draw.c" -L"$wgpu/lib" -lwgpu_native -o paint.so
cp CompareEmissiveStrength.glb "$root"/backends/gfx-web/lit.{js,wgsl} "$demo/paint.js" web/
mkdir -p "$root/target"
python3 -u "$demo/check.py" "$root/target/materials.png"
