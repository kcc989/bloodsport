#!/usr/bin/env bash
# Called in the isolated build directory by texture.sh --tangent.
set -euo pipefail
root=$1
demo=$root/examples/assets/tangent
base=https://raw.githubusercontent.com
for file in NormalTangentTest.gltf NormalTangentTest0.bin NormalTangentTest_Normal.png mikktspace.{c,h}; do
    case "$file" in
        mikktspace.*) url="$base/mmikk/MikkTSpace/3e895b49d05ea07e4c2133156cfa94369e19e409/$file" ;;
        *) url="$base/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/NormalTangentTest/glTF/$file" ;;
    esac
    if [[ -f "$root/target/assets/tangent/$file" ]]; then
        cp "$root/target/assets/tangent/$file" .
    elif [[ $file == NormalTangentTest_Normal.png && -f "$root/target/assets/$file" ]]; then
        cp "$root/target/assets/$file" .
    else
        curl -fsSL --max-filesize 1048576 "$url" -o "$file"
    fi
done
sha256sum -c "$demo/samples.sha256"
clang -shared -fPIC -O2 -I. "$demo/reference.c" mikktspace.c -lm -o reference.so
cp NormalTangentTest.gltf NormalTangentTest0.bin "$demo"/frames.{js,wgsl} web/
mkdir -p "$root/target"
python3 "$demo/check.py" "$root/target/tangents.png"
