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
export AUTHORED=0 FULL_RIG=0
case "${1:-}" in
    --full-rig) export LIT_BASE_LEVEL=1 AUTHORED=1 FULL_RIG=1 ;;
    --authored) export LIT_BASE_LEVEL=1 AUTHORED=1 ;;
    --lit-base-level) export LIT_BASE_LEVEL=1 ;;
    "") export LIT_BASE_LEVEL=0 ;;
    *) echo "Usage: $0 [--lit-base-level|--authored|--full-rig]" >&2; exit 2 ;;
esac
src=$root/examples/assets/import
python3 scripts/sdk.py "$kit" --with-hosts
args=(--package assets --package animation --package gfx --gfx-adapter mesh)
if ((LIT_BASE_LEVEL)); then args+=(--gfx-adapter lit); fi
python3 scripts/sdk.py "$kit" --install "$stage/sdk" "${args[@]}" > "$stage/members.json"
python3 scripts/sdk.py "$kit" --audit "$stage/sdk" "${args[@]}" > "$stage/audit.json"
cp -R "$src"/{native,reader,render,model.py} "$stage/"
cd "$stage"
if ((AUTHORED)); then
    cp "$root"/target/assets/alien.glb .
    echo 'c692788ae784fbf942af51c335c1a74ec8528c95c1c7b14cde4375cb18ee38bc  alien.glb' | sha256sum -c -
else
    cp "$root"/target/{Knight.glb,assets/RiggedSimple.glb} .
    echo '60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168  Knight.glb'|sha256sum -c -
    grep RiggedSimple "$src/samples.sha256"|sha256sum -c -
fi
cp render/draw.blood reader/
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
