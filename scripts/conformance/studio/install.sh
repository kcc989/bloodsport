#!/usr/bin/env bash
# Export an editable standalone project. The resulting project needs no checkout.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
    echo 'Usage: scripts/conformance/studio/install.sh NEW_DIRECTORY'
    echo 'See scripts/conformance/studio/README.md for the Linux and Chromium prerequisites.'
    exit 0
fi
[[ $# == 1 && -n $1 ]] || fail 'Usage: scripts/conformance/studio/install.sh NEW_DIRECTORY'
[[ ! -e $1 && ! -L $1 ]] || fail 'Choose a new project directory.'
project=$(realpath -m -- "$1")
root=$(cd "$(dirname "$0")/../../.." && pwd -P)
[[ "$project/" != "$root/"* ]] || fail 'Choose a destination outside the SDK checkout.'
python3 -c 'import numpy' || fail 'Install NumPy in this Python environment.'
source "$root/scripts/conformance/linux-host.sh"
mkdir -- "$project"
cd "$root"
sdk=$PWD/scripts/sdk.py
here=scripts/conformance/studio
kit=$project/kit.tar.gz
roots=(--package input --package physics --package assets --package animation --package bloodsport.audio
       --package gfx --gfx-adapter commands --gfx-adapter outline --gfx-adapter native)
python3 "$sdk" "$kit" --with-hosts
python3 "$sdk" "$kit" --install "$project/sdk" "${roots[@]}"
python3 "$sdk" "$kit" --audit "$project/sdk" "${roots[@]}" > "$project/audit.json"
mkdir "$project"/{app,web}
cp -R "$here/native" "$project/"
cp "$here"/*.blood "$here"/package.web "$project/app/"
cp "$here"/{index.html,studio.js,scene.wgsl,display.wgsl,conformance.json} "$project/web/"
cp "$here"/{check.py,sources.sha256} scripts/conformance/rebuild.py "$project/"
cp "$project/sdk/backends/gfx-web"/{commands,readback}.js "$project/web/"
cp "$project/sdk/packages/gfx"/{shadow,outline}.wgsl "$project/web/"
python3 examples/rig-view/knight.py
cp target/rig-view/web/knight.{rgba,glb} "$project/web/"
cd "$project"
python3 - <<'PY'
from pathlib import Path
import json
lock=json.loads(Path("audit.json").read_text())
members=["app"]+["sdk/"+p["path"] for p in lock["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"'+lock["toolchain"]+'",members:'+json.dumps(members)+'}\n')
PY
timeout 720s python3 rebuild.py
timeout 180s python3 check.py
python3 "$sdk" "$kit" --audit sdk "${roots[@]}" > after.json
cmp audit.json after.json
printf 'Verified %s\n' "$project"
printf 'Serve the viewer with python3 -m http.server 8000 --bind 127.0.0.1 --directory %q\n' "$project/web"
