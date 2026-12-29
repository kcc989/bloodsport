#!/usr/bin/env bash
# Build the two-pose Knight example with installed SDK packages and public shaders.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
WGPU_HOME=$(realpath "$WGPU_HOME")
export WGPU_HOME
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
kit=$out/kit.tar.gz
selection=(--package gfx --gfx-adapter commands --gfx-adapter shaders --package assets --package animation)
audit() { "$root/tools/cli/bloodsport" kit "$kit" --audit "$out/sdk" "${selection[@]}"; }
python3 backends/bloodshot-core/verify.py
tools/cli/bloodsport kit "$kit" --with-hosts
tools/cli/bloodsport kit "$kit" --install "$out/sdk" "${selection[@]}"
audit > "$out/before.json"
python3 examples/rig-view/knight.py
demo=examples/draw/field/stride
mkdir -p "$out/field" "$out/examples/draw/field" "$out/target/stride/web"
cp examples/draw/field/*.blood "$out/field/"
cp -R "$demo" "$out/examples/draw/field/"
cp target/rig-view/web/knight.glb examples/draw/field/encode.wgsl "$out/target/stride/web/"
cd "$out"
ln -s sdk/vendor vendor
ln -s sdk/backends backends
python3 - <<'PY'
import json
from pathlib import Path
kit = json.loads(Path("before.json").read_text())
assert set(kit["packages"]) == {"animation", "assets", "gfx", "bloodshot"}
assert kit["gfx_adapters"] == ["commands", "shaders"]
members = ["field", "examples/draw/field/stride"] + ["sdk/" + row["path"] for row in kit["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"' + kit["toolchain"] +
                                   '",members:' + json.dumps(members) + '}\n')
PY
cp "$demo"/{*.wgsl,app.js,index.html} sdk/packages/gfx/{motion,motion_skin,temporal,shadow}.wgsl \
   sdk/backends/gfx-web/{commands,readback}.js target/stride/web/
timeout 120s blood check
timeout 120s blood test
timeout 120s blood build stride --target wasm32-unknown-unknown --emit cdylib -o target/stride/web/stride.wasm
timeout 120s blood build stride --emit cdylib --emit-header target/stride/stride.h -o target/stride/libstride.so
timeout 120s "$demo/native.sh"
timeout 120s python3 "$demo/reference.py"
timeout 180s python3 "$demo/check.py"
audit > after.json
cmp before.json after.json
