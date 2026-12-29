#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
archive=$stage/kit.tar.gz
fetch=0
for arg in "$@"; do
    if [[ $arg == --fetch ]]; then fetch=1; else archive=$(realpath -e "$arg"); fi
done
if [[ ! -e $archive ]]; then tools/cli/bloodsport kit "$archive"; fi
mkdir "$stage/app"
tools/cli/bloodsport kit "$archive" --install "$stage/app/sdk" --package assets --package animation > "$stage/members.json"
tools/cli/bloodsport kit "$archive" --audit "$stage/app/sdk" --package assets --package animation >/dev/null
cp -R examples/assets/import/{native,reader,check.py,samples.sha256} "$stage/app/"
cd "$stage/app"
python3 - <<'PY'
import json
from pathlib import Path
members=json.loads(Path("../members.json").read_text())
assert set(members)=={"sdk/packages/assets","sdk/packages/animation","sdk/backends/bloodshot-core"}
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25",members:'+json.dumps(members+["reader","native"])+'}')
PY
for model in RiggedSimple CesiumMan; do
    if [[ -f "$root/target/assets/$model.glb" ]]; then
        cp "$root/target/assets/$model.glb" .
    elif ((fetch)); then
        curl -fsSL --max-filesize 524288 "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/$model/glTF-Binary/$model.glb" -o "$model.glb"
    else
        echo "Missing target/assets/$model.glb. Supply it locally or use --fetch." >&2
        exit 1
    fi
done
sha256sum -c samples.sha256
"$blood" check
"$blood" test
mkdir web
"$blood" build importer.main -o cook
"$blood" build reader --target wasm32-unknown-unknown --emit cdylib -o web/reader.wasm
python3 check.py
