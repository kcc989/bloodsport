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
src=$root/examples/assets/import
python3 scripts/sdk.py "$kit" --with-hosts
args=(--package assets --package animation --package gfx --gfx-adapter mesh)
python3 scripts/sdk.py "$kit" --install "$stage/sdk" "${args[@]}" > "$stage/members.json"
python3 scripts/sdk.py "$kit" --audit "$stage/sdk" "${args[@]}" > "$stage/audit.json"
cp -R "$src"/{native,reader,render} "$stage/"
cp "$root"/target/{Knight.glb,assets/RiggedSimple.glb} "$stage/"
cd "$stage"
echo '60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168  Knight.glb'|sha256sum -c -
grep RiggedSimple "$src/samples.sha256"|sha256sum -c -
cp render/draw.blood reader/
sed -i 's/"inspect_skin"/"inspect_skin","draw_skin","publish_base"/' reader/package.blood
python3 - <<'PY'
import json
members=json.load(open("members.json"))
assert set(json.load(open("audit.json"))["packages"])=={"gfx","assets","animation","bloodshot"}
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members+["native","reader"])+'}')
PY
mkdir web
cp sdk/backends/gfx-web/mesh.{js,wgsl} web/
"$blood" check
"$blood" test
"$blood" build importer.main -o cook
"$blood" build reader --emit cdylib -o reader.so
"$blood" build reader --target wasm32-unknown-unknown --emit cdylib -o web/reader.wasm
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sdk/packages/assets:${PYTHONPATH:-}" python3 render/render.py
python3 "$root/scripts/sdk.py" "$kit" --audit sdk "${args[@]}" | cmp - audit.json
cp import-*.png "$root/target/"
