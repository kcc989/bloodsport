#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
(cd target/assets && grep "  Fox.glb$" "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -)
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sdk=$root/scripts/sdk.py
src=$root/examples/animation/interrupt
python3 "$sdk" "$tmp/sdk.tar.gz"
mkdir "$tmp/consumer"
cd "$tmp/consumer"
args=(--package assets --package animation)
python3 "$sdk" ../sdk.tar.gz --install sdk "${args[@]}" > members.json
python3 "$sdk" ../sdk.tar.gz --audit sdk "${args[@]}"
mkdir app web
cp "$src/sample.blood.in" app/main.blood
cp "$src"/{play.js,index.html} "$root/target/assets/Fox.glb" web/
python3 - <<'PY'
import json
members = ["app"]+json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
echo 'Package {name:"fades",deps:[Dep {name:"assets"},Dep {name:"animation"},Dep {name:"bloodshot"}],
 ffi:Ffi {symbols:["open_player","open_human","close_player","step_player"]}}' > app/package.blood
"$blood" check
"$blood" test
"$blood" build fades --emit cdylib -o fades.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build fades --emit cdylib --target wasm32-unknown-unknown -o web/fades.wasm
if [[ ${1:-} == --knight ]]; then
    echo "60428e3abc09ba83e595d256e3af8c5c976b46cdae599f0802fc82b4a3445168  $root/target/Knight.glb" | sha256sum -c -
    cp "$root/target/Knight.glb" web/
fi
python3 "$src/bench.py"
mkdir -p "$root/target/interrupt"
cp web/{index.html,play.js,Fox.glb,fades.wasm} comparison.png contacts.png phase.png limits.png project.png "$root/target/interrupt/"
if [[ -f web/Knight.glb ]]; then cp web/Knight.glb human.png "$root/target/interrupt/"; fi
