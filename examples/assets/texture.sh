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
cp examples/assets/texture/bridge.blood examples/assets/transform/quad.blood examples/assets/tangent/frames.blood examples/assets/paint/paint.blood examples/assets/mask/material.blood examples/assets/blend/plan.blood "$stage/bridge/"
cp examples/assets/texture/main.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "gfx", "demo", "bridge"] }' > workspace.blood
echo 'Package { name:"texture_demo", entry:"texture_demo.main", caps:[.Fs,.Stdio], deps:[Dep {name:"gfx"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' > demo/package.blood
echo 'Package { name:"texture_bridge", deps:[Dep {name:"gfx"},Dep {name:"assets"},Dep {name:"bloodshot"}], ffi:Ffi {symbols:["verify_bmas","mip_upload","sample_tile","validate_mips","card_plan","selected_plan","color_plan","compute_plan","quad_plan","multi_plan","frame_plan","paint_plan","inspect_emission","mask_plan","mask_spot","blend_plan"]} }' > bridge/package.blood
"$blood" check
"$blood" test
"$blood" build texture_demo.main -o inspect
PYTHONPATH="$stage/assets" python3 "$root/examples/assets/texture/check.py"
python3 assets/cook_texture.py alpha.png png
python3 assets/cook_texture.py white.jpg jpeg
./inspect
"$blood" build texture_bridge --target wasm32-unknown-unknown --emit cdylib -o reader.wasm
node "$root/examples/assets/texture/check.mjs"
if [[ ${1:-} == --box || ${1:-} == --sample ]]; then
    cp "$root/target/assets/BoxTextured.glb" .
    grep '  BoxTextured.glb$' "$root/examples/assets/samples.sha256" | sha256sum -c -
    ./inspect
    python3 assets/cook_texture.py embedded.png box
    ./inspect
    node "$root/examples/assets/texture/check.mjs" --box
fi

if [[ ${1:-} == --sample ]]; then
    cp "$root/target/assets/NormalTangentTest_Normal.png" .
    echo "9cebea6c513ddfb1f5f5c761c08bca1468d2283a3cd9772bba3a57e484862ead  NormalTangentTest_Normal.png" | sha256sum -c -
    python3 assets/cook_texture.py NormalTangentTest_Normal.png normal
fi
if [[ ${1:-} == --sample || ${1:-} == --transform || ${1:-} == --tangent || ${1:-} == --blend || ${1:-} == --paint || ${1:-} == --cutout ]]; then
    "$blood" build texture_bridge --emit cdylib --emit-header reader.h -o libreader.so
    wgpu=${WGPU_HOME:-$root/.tools/wgpu-v29.0.1.1}
    export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    clang -std=c2x -O2 -shared -fPIC -I. -I"$wgpu/include" -I"$root/backends/gfx-wgpu" \
        -I"$root/vendor/bloodshot/src/linux" "$root/examples/assets/texture/sampling.c" \
        "$root/backends/platform-native/files.c" -pthread -L. -lreader -L"$wgpu/lib" -lwgpu_native -o sample.so
    mkdir web
    cp "$root/backends/platform-web/host.js" web/
    cp reader.wasm "$root"/backends/gfx-web/{commands,readback}.js "$root"/examples/assets/texture/{variants.js,variants.wgsl,levels.js,sampling.js,sampling.wgsl,card.wgsl} web/
    if [[ ${1:-} == --blend || ${1:-} == --paint || ${1:-} == --cutout ]]; then
        demo=paint
        if [[ ${1:-} != --paint ]]; then demo=mask; fi
        bash "$root/examples/assets/$demo/run.sh" "$root" "$wgpu" "${1:-}"
        exit
    fi
    if [[ ${1:-} == --tangent ]]; then
        bash "$root/examples/assets/tangent/run.sh" "$root"
        exit
    fi
    if [[ ${1:-} == --transform ]]; then
        cp "$root"/examples/assets/transform/{quad.js,quad.wgsl} web/
        (cd web
         if [[ -f "$root/target/assets/uv/MultiUVTest.glb" ]]; then
             cp "$root/target/assets/uv/MultiUVTest.glb" .
         else
             curl -fsSL --max-filesize 1048576 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/MultiUVTest/glTF-Binary/MultiUVTest.glb" -o MultiUVTest.glb
         fi
         for file in TextureTransformTest.{gltf,bin} Arrow.png UV.png; do
             if [[ -f "$root/target/assets/uv/$file" ]]; then
                 cp "$root/target/assets/uv/$file" .
             else
                 curl -fsSL --max-filesize 1048576 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/TextureTransformTest/glTF/$file" -o "$file"
             fi
         done
         sha256sum -c "$root/examples/assets/transform/samples.sha256")
        mkdir -p "$root/target"
        python3 "$root/examples/assets/transform/check.py" "$root/target/transform.png"
        exit
    fi
    PYTHONPATH="$stage/assets" python3 "$root/examples/assets/texture/sampling.py" "$root/target/coverage.png"
fi
