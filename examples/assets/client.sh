#!/usr/bin/env bash
# Package HEAD, then build an independent native and browser client from the installed kit.
set -euo pipefail
if [[ $# == 0 ]]; then
    stage=$(mktemp -d)
    trap 'rm -rf "$stage"' EXIT
    archive=$stage/kit.tar.gz
elif [[ $# == 2 ]]; then
    archive=$(realpath "$1")
    mkdir -- "$2"
    stage=$(realpath "$2")
else
    echo "Usage: $0 [existing-kit.tar.gz new-directory]" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
export BLOOD=$(realpath "$blood")
if [[ $# == 0 ]]; then tools/cli/bloodsport kit "$archive"; fi
mkdir "$stage/client"
tools/cli/bloodsport kit "$archive" --install "$stage/client/sdk" --package assets --package animation > "$stage/members.json"
tools/cli/bloodsport kit "$archive" --audit "$stage/client/sdk" --package assets --package animation > /dev/null
cp -R examples/assets/client/{reader,native} "$stage/client"
python3 examples/skin/fixture.py "$stage/input.glb"
python3 examples/assets/cook.py "$stage/input.glb" "$stage/client/web" --node 0 --clip 0 --zlib
cd "$stage/client"
python3 - <<'PY'
import json
from pathlib import Path
members = json.loads(Path("../members.json").read_text())
assert set(members) == {"sdk/packages/assets","sdk/packages/animation","sdk/backends/bloodshot-core"}
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25",members:'+json.dumps(members+["reader","native"])+'}')
PY
"$BLOOD" check
"$BLOOD" test
"$BLOOD" build player.main -o sample
"$BLOOD" build reader --target wasm32-unknown-unknown --emit cdylib -o web/reader.wasm
cd web
../sample > native.json
cat native.json
python3 "$root/examples/assets/client/check.py"
