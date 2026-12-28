#!/usr/bin/env bash
set -euo pipefail
: "${1:?Choose a new directory}"
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
export WGPU_HOME=$(realpath "$WGPU_HOME")
mkdir -- "$1"
project=$(realpath "$1")
cd "$(dirname "$0")/../../.."
root=$PWD
export PATH="$PWD/.tools/blood:$PATH"
here=scripts/conformance/steps
kit=$project/kit.tar.gz
args=(--package input --package animation --package assets --package physics --package gfx --gfx-adapter lit)
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$project/sdk" "${args[@]}"
mkdir "$project"/{app,web}
cp "$here"/{steps.blood,package.blood} examples/rig-view/{main,batch}{,_exports}.blood "$project/app/"
sed 's/Ffi {/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] },/' "$here/package.blood" >"$project/app/package.web"
cp "$here"/{index.html,steps.js,conformance.json} "$project/web/"
cp "$project/sdk/backends/gfx-web"/lit.{js,wgsl} "$project/web/"
cp "$here"/{check.py,capture.c} scripts/conformance/rebuild.py "$project/"
python3 "$here/cook.py" "$project"
cd "$project"
timeout 720s python3 rebuild.py
timeout 240s python3 check.py
python3 "$root/scripts/sdk.py" "$kit" --audit sdk "${args[@]}" >audit.json
