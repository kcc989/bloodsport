#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
if [[ ! -f target/Knight.glb ]]; then echo "Supply target/Knight.glb as described in playback/README.md" >&2; exit 1; fi
python3 examples/rig-view/knight.py --frames
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sdk=$root/scripts/sdk.py
src=$root/examples/animation/playback
python3 "$sdk" "$tmp/sdk.tar.gz" --with-hosts
mkdir "$tmp/consumer"
cd "$tmp/consumer"
args=(--package assets --package animation --package gfx)
if [[ ${1:-} == --native ]]; then args+=(--gfx-adapter lit --gfx-adapter native); fi
python3 "$sdk" ../sdk.tar.gz --install sdk "${args[@]}" > members.json
python3 "$sdk" ../sdk.tar.gz --audit sdk "${args[@]}"
mkdir app web
cp "$root"/examples/rig-view/*.blood app/
cp "$src/live.blood.in" app/live.blood
sed -i 's/"rig_reference"/"rig_reference","live_open","live_inputs","live_close","live_sample"/' app/package.blood
cp sdk/backends/gfx-web/lit.{js,wgsl} "$src"/{index.html,live.js,timing.js} web/
cp "$root"/target/rig-view/web/{frames.glb,knight.rgba} web/
python3 - <<'PY'
import json
members = ["app"]+json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
"$blood" check
"$blood" test
"$blood" build rig_view --emit cdylib -o rig.so
"$blood" build rig_view --target wasm32-unknown-unknown --emit cdylib -o web/rig.wasm
if [[ ${1:-} == --native ]]; then
    export WGPU_HOME=${WGPU_HOME:-$root/.tools/bgpu-v0.1.4} BLOOD=$blood
    bash "$root/examples/assets/native/build.sh" "$PWD/gpu.so" sdk/packages/gfx sdk/backends/gfx-native
    export PYTHONPATH="$root/examples/assets/native${PYTHONPATH:+:$PYTHONPATH}"
fi
python3 "$src/run.py" "$root/target/playback.png" "$@"
