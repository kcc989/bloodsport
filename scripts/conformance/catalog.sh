#!/usr/bin/env bash
# Two independent installations from the same local kit.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
: "${1:?Supply a fresh output directory}"
mkdir "$1"
out=$(cd "$1" && pwd)
kit="$out/sdk.tar.gz"
python3 scripts/sdk.py "$kit" --with-hosts --with-extras
install_client() {
    local folder=$1
    shift
    mkdir "$folder"
    python3 scripts/sdk.py "$kit" --install "$folder/sdk" "$@"
    python3 scripts/sdk.py "$kit" --audit "$folder/sdk" "$@" >"$folder/audit.json"
}

# Use the platformer's existing storage, buffered action and trace logic.
install_client "$out/player" --package bs_world --package bs_action --package bs_replay --package bs_inspector
cp -R examples/platformer "$out/player/app"
(
    cd "$out/player"
    test ! -e sdk/packages
    test ! -e sdk/backends
    cat >workspace.blood <<'BLOOD'
Workspace {
    toolchain: "0.0.25"
    members: ["app","sdk/extras/action","sdk/extras/replay","sdk/extras/world","sdk/tools/inspector"]
}
BLOOD
    blood check
    blood test
    blood build bs_platformer.main -o player
    echo '[1,0,0,0,0,0,0,1,0,0]' | ./player >trace.jsonl
    python3 - <<'PY'
import json
from pathlib import Path
rows = [json.loads(line) for line in Path("trace.jsonl").read_text().splitlines()]
assert len(rows) == 20
assert [row["value"] for row in rows[1::2]] == [4,7,9,10,10,9,7,4,0,4]
assert all(row["stream"] == "player.height" and row["tick"] == i for i,row in enumerate(rows[1::2]))
print("Standalone buffered jump and trace passed")
PY
)

# Install the rendering and asset paths without any optional helpers.
install_client "$out/art" --package gfx --package assets
cd "$out/art"
test ! -e sdk/extras
test ! -e sdk/tools
mkdir -p examples/mesh target/mesh/web texture bridge
cp "$root"/examples/mesh/{exports.blood,main.blood,package.blood,cube.py,check_web.py,check.c} examples/mesh/
cp "$root"/examples/mesh/{app.js,index.html} sdk/backends/gfx-web/mesh.{wgsl,js} target/mesh/web/
cp "$root"/examples/assets/texture/{main.blood,check.py,check.mjs} texture/
cp "$root/examples/assets/texture/bridge.blood" bridge/
cat >workspace.blood <<'BLOOD'
Workspace {
    toolchain: "0.0.25"
    members: ["examples/mesh","texture","bridge","sdk/backends/bloodshot-core","sdk/packages/assets","sdk/packages/gfx"]
}
BLOOD
echo 'Package { name:"texture_demo", entry:"texture_demo.main", caps:[.Fs,.Stdio], deps:[Dep {name:"gfx"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' > texture/package.blood
echo 'Package { name:"texture_bridge", deps:[Dep {name:"assets"},Dep {name:"bloodshot"}], ffi:Ffi {symbols:["verify_bmas"]} }' > bridge/package.blood
blood check
blood test
blood build texture_demo.main -o inspect
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/sdk/packages/assets" python3 texture/check.py
python3 sdk/packages/assets/cook_texture.py alpha.png png
python3 sdk/packages/assets/cook_texture.py white.jpg jpeg
./inspect
blood build texture_bridge --target wasm32-unknown-unknown --emit cdylib -o reader.wasm
node texture/check.mjs
python3 examples/mesh/cube.py >target/mesh/web/cube.glb
blood build mesh_demo --target wasm32-unknown-unknown --emit cdylib -o target/mesh/web/mesh.wasm
blood build mesh_demo --emit cdylib --emit-header target/mesh/mesh.h -o target/mesh/libmesh.so
clang -std=c17 -Wall -Itarget/mesh examples/mesh/check.c -Ltarget/mesh -lmesh -o target/mesh/check
(cd target/mesh && LD_LIBRARY_PATH="$PWD${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" ./check)
python3 examples/mesh/check_web.py
if [[ -n ${WGPU_HOME:-} ]]; then
    # Resolve the same C23 shader embeds as an external native application.
    clang -std=c23 -fsyntax-only -I"$WGPU_HOME/include" -Isdk/backends/gfx-wgpu \
        --embed-dir=sdk/backends/gfx-web -x c - <<'C'
#include <stdint.h>
#include "lit.h"
#include "post.h"
C
fi
python3 "$root/scripts/sdk.py" "$kit" --audit sdk --package gfx --package assets >/dev/null
