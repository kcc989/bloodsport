#!/usr/bin/env bash
# Build the independent viewer only from the installed host kit and app sources.
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/sdk.tar.gz
export AUTHORED=0 FULL_RIG=0 GROUPS_VIEW=0
case "${1:-}" in
    --groups)
        export LIT_BASE_LEVEL=1 GROUPS_VIEW=1 GROUP_ORDER=${2:-2,0,1}
        case "$GROUP_ORDER" in
            0,1,2|0,2,1|1,0,2|1,2,0|2,0,1|2,1,0) ;;
            *) echo "Supply a permutation of 0,1,2" >&2; exit 2 ;;
        esac
        ;;
    --full-rig) export LIT_BASE_LEVEL=1 AUTHORED=1 FULL_RIG=1 ;;
    --authored) export LIT_BASE_LEVEL=1 AUTHORED=1 ;;
    --lit-base-level) export LIT_BASE_LEVEL=1 ;;
    "") export LIT_BASE_LEVEL=0 ;;
    *) echo "Usage: $0 [--lit-base-level|--authored|--full-rig|--groups [2,0,1]]" >&2; exit 2 ;;
esac
src=$root/examples/assets/import
python3 scripts/sdk.py "$kit" --with-hosts
args=(--package assets --package animation --package gfx --gfx-adapter mesh)
if ((LIT_BASE_LEVEL)); then args+=(--gfx-adapter lit); fi
python3 scripts/sdk.py "$kit" --install "$stage/sdk" "${args[@]}" > "$stage/members.json"
python3 scripts/sdk.py "$kit" --audit "$stage/sdk" "${args[@]}" > "$stage/audit.json"
cp -R "$src"/{native,reader,render,model.py} "$stage/"
cd "$stage"
if ((GROUPS_VIEW)); then
    cp "$root"/target/assets/mannequiny.glb .
    echo '6b0273d9e8eef159aee9cbc0e75752bbe6abbea56fbcb1a8534e6173f80dda3c  mannequiny.glb' | sha256sum -c -
elif ((AUTHORED)); then
    cp "$root"/target/assets/alien.glb .
    echo 'c692788ae784fbf942af51c335c1a74ec8528c95c1c7b14cde4375cb18ee38bc  alien.glb' | sha256sum -c -
else
    cp "$root"/target/{Knight.glb,assets/RiggedSimple.glb} .
    echo '60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168  Knight.glb'|sha256sum -c -
    grep RiggedSimple "$src/samples.sha256"|sha256sum -c -
fi
cp render/draw.blood reader/
# Only the mannequin preview permits the larger measured tint error.
tolerance=0.008
if ((GROUPS_VIEW)); then tolerance=0.009; fi
printf 'namespace reader\npriv fn white_limit() -> f32 { %s }\n' "$tolerance" > reader/profile.blood
sed -i 's/"inspect_skin"/"inspect_skin","draw_skin","publish_base","publish_map"/' reader/package.blood
python3 - <<'PY'
import json
members=json.load(open("members.json"))
assert set(json.load(open("audit.json"))["packages"])=={"gfx","assets","animation","bloodshot"}
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members+["native","reader"])+'}')
PY
mkdir web
cp sdk/backends/gfx-web/mesh.{js,wgsl} web/
if ((LIT_BASE_LEVEL)); then
    cp render/light.blood reader/
    sed -i 's/deps:\[/deps:[Dep {name:"gfx"},/;s/"inspect_skin"/"inspect_skin","lit_skin"/' reader/package.blood
    cp sdk/backends/gfx-web/lit.{js,wgsl} web/
    wgpu=${WGPU_HOME:-$root/.tools/wgpu-v29.0.1.1}
    clang -std=c23 -O2 -fPIC -shared --embed-dir=sdk/backends/gfx-web \
        -Isdk/vendor/bloodshot/src/linux -Isdk/backends/gfx-wgpu -I"$wgpu/include" \
        "$src/../paint/draw.c" -L"$wgpu/lib" -lwgpu_native -o paint.so
    export LD_LIBRARY_PATH="$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
"$blood" check
"$blood" test
"$blood" build importer.main -o cook
"$blood" build reader --emit cdylib -o reader.so
"$blood" build reader --target wasm32-unknown-unknown --emit cdylib -o web/reader.wasm
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sdk/packages/assets:${PYTHONPATH:-}" python3 render/render.py
python3 "$root/scripts/sdk.py" "$kit" --audit sdk "${args[@]}" | cmp - audit.json
cp import-*.png "$root/target/"
