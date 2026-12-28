#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/app" "$stage/web"
cp examples/animation/inspector/app.blood.in "$stage/app/app.blood"
cp examples/animation/inspector/mapping.blood.in "$stage/app/mapping.blood"
cp target/assets/{CesiumMan,RiggedFigure,Fox}.glb "$stage/web/"
cd "$stage"
(cd web && grep -E '  (CesiumMan|RiggedFigure|Fox)\.glb$' "$root/examples/assets/rigs/samples.sha256" | sha256sum -c -)
python3 "$root/examples/animation/inspector/split.py"
if [[ ${1:-} == --installed || ${1:-} == --mapping || ${1:-} == --serve-mapping ]]; then
    sdk=$root/scripts/sdk.py
    args=(--package assets --package animation)
    (cd "$root" && python3 "$sdk" "$stage/sdk.tar.gz")
    python3 "$sdk" sdk.tar.gz --install sdk "${args[@]}" >members.json
    python3 "$sdk" sdk.tar.gz --audit sdk "${args[@]}"
    python3 - <<'PYTHON'
import json
members = ["app"] + json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PYTHON
else
    cp -R "$root"/packages/{assets,animation} "$root"/backends/bloodshot-core .
    echo 'Workspace {toolchain:"0.0.25", members:["assets","animation","bloodshot-core","app"]}' >workspace.blood
fi
echo 'Package {name:"pose_view",ffi:Ffi {symbols:["sample_graph","sample_program","sample_external","edit_events","sample_mapping","sample_chains","sample_twist","sample_roll"]},
 deps:[Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"}]}' >app/package.blood
"$blood" check
"$blood" test
"$blood" build pose_view --emit cdylib -o view.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build pose_view --target wasm32-unknown-unknown --emit cdylib -o web/view.wasm
cp "$root"/examples/animation/inspector/{index.html,view.js,blend.json,ease.json,fox-mask.json} web/
if [[ ${1:-} == --mapping || ${1:-} == --serve-mapping ]]; then
    src=$root/examples/animation/inspector
    cp "$root/target/Knight.glb" "$src"/{mapping.html,twist.js} web/
    python3 "$src/correspondence.py" "$src/humanoid.json" web/CesiumMan.glb web/Knight.glb >web/map.json
fi
if [[ ${1:-} == --serve || ${1:-} == --serve-mapping ]]; then
    python3 -m http.server 8027 --bind 127.0.0.1 --directory web
else
    python3 "$root/examples/animation/inspector/test.py" "$root/target/pose-inspector.png"
    if [[ ${1:-} == --mapping ]]; then
        python3 "$src/mapping_test.py" "$root/target/correspondence.png"
    fi
fi
