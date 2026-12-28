#!/usr/bin/env bash
# Export an editable standalone project. The resulting project needs no checkout.
set -euo pipefail
: "${1:?Choose a new project directory}"
: "${WGPU_HOME:?Set WGPU_HOME to wgpu-native 29.0.1.1}"
export WGPU_HOME=$(realpath "$WGPU_HOME")
mkdir -- "$1"
project=$(realpath "$1")
cd "$(dirname "$0")/../../.."
export PATH="$PWD/.tools/blood:$PATH"
sdk=$PWD/scripts/sdk.py
here=scripts/conformance/studio
kit=$project/kit.tar.gz
roots=(--package input --package physics --package assets --package animation --package bloodsport.audio
       --package gfx --gfx-adapter commands --gfx-adapter outline)
python3 "$sdk" "$kit" --with-hosts
python3 "$sdk" "$kit" --install "$project/sdk" "${roots[@]}"
python3 "$sdk" "$kit" --audit "$project/sdk" "${roots[@]}" > "$project/audit.json"
mkdir "$project"/{app,web}
cp "$here"/*.blood "$here"/package.web "$project/app/"
cp "$here"/{index.html,studio.js,scene.wgsl,display.wgsl,conformance.json} "$project/web/"
cp "$here"/{check.py,capture.c,sources.sha256} scripts/conformance/rebuild.py "$project/"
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
