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
src=$root/examples/animation/rates
python3 "$sdk" "$tmp/sdk.tar.gz"
mkdir "$tmp/consumer"
cd "$tmp/consumer"
args=(--package assets --package animation)
python3 "$sdk" ../sdk.tar.gz --install sdk "${args[@]}" > members.json
python3 "$sdk" ../sdk.tar.gz --audit sdk "${args[@]}"
mkdir app web
cp "$src/sample.blood.in" app/main.blood
cp "$src/bench.js" "$root/target/rig-view/web/frames.glb" web/
python3 - <<'PY'
import json
members = ["app"]+json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
echo 'Package {name:"rates",deps:[Dep {name:"assets"},Dep {name:"animation"},Dep {name:"bloodshot"}],
 ffi:Ffi {symbols:["open_rates","close_rates","step_rates"]}}' > app/package.blood
"$blood" check
"$blood" test
"$blood" build rates --emit cdylib -o rates.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build rates --emit cdylib --target wasm32-unknown-unknown -o web/rates.wasm
python3 "$src/bench.py"
