#!/usr/bin/env bash
# Offline by default. Optionally retain a self-contained, editable project.
set -euo pipefail
if [[ ${1:-} == --project ]]; then
    : "${2:?Supply a new project directory}"
    mkdir "$2"
    project=$(cd "$2" && pwd)
    shift 2
else
    project=$(mktemp -d)
    trap 'rm -rf "$project"' EXIT
fi
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
sdk=$root/scripts/sdk.py
src=$root/examples/animation/gallery
python3 scripts/conformance/gallery-assets.py --offline
cd "$project"
args=(--package assets --package animation --package gfx --gfx-adapter mesh --gfx-adapter native)
python3 "$sdk" sdk.tar.gz --with-hosts
python3 "$sdk" sdk.tar.gz --install sdk "${args[@]}" > members.json
python3 "$sdk" sdk.tar.gz --audit sdk "${args[@]}" > audit.json
mkdir app
cp "$src/app.blood.in" app/app.blood
cp "$src"/{index.html,gallery.js,run.py,native.py,build.sh} .
cp -R "$root/examples/assets/native" gpu
sed -n '/^## Image credits/,$p' "$src/README.md" > CREDITS.md
cp "$root"/target/assets/{CesiumMan,Fox,AnimatedMorphCube,MorphPrimitivesTest}.glb .
grep -E '  (CesiumMan|Fox)\.glb$' "$root/examples/assets/rigs/samples.sha256" > samples.sha256
cat "$root/examples/animation/morph/samples.sha256" >> samples.sha256
python3 - <<'PY'
import json
lock = json.load(open("audit.json"))
if (set(lock["packages"]) != {"gfx","assets","animation","bloodshot"}
        or set(lock["hosts"]) != {"gfx","assets"}
        or {p for p in lock["hosts"]["gfx"] if not p.startswith("backends/gfx-native/")} != {"backends/gfx-web/mesh.js","backends/gfx-web/mesh.wgsl"}
        or any(p["allow_ffi"] or p["caps"] for p in lock["packages"].values())):
    raise SystemExit("unexpected gallery dependencies")
members = ["app"]+json.load(open("members.json"))
open("workspace.blood","w").write('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
echo 'Package {name:"gallery",ffi:Ffi {symbols:["cook","sample","retain_clip","release_clip"]},
 deps:[Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"},Dep {name:"gfx"}]}' >app/package.blood
export WGPU_HOME=${WGPU_HOME:-$root/.tools/bgpu-v0.1.4}
./build.sh "$@"
python3 "$sdk" sdk.tar.gz --audit sdk "${args[@]}" | cmp - audit.json
cp gallery.png "$root/target/gallery.png"
if [[ ${1:-} == --native ]]; then cp gallery-native.png "$root/target/gallery-native.png"; fi
