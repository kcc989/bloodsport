#!/usr/bin/env bash
# Run from a clean committed revision. SDK archives are packed from HEAD.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
project=$(mktemp -d)
trap 'rm -rf "$project"' EXIT
args=(--package gfx --gfx-adapter lit --package assets --package animation)
python3 scripts/sdk.py "$project/kit.tar.gz" --with-hosts
python3 scripts/sdk.py "$project/kit.tar.gz" --install "$project/sdk" "${args[@]}" > "$project/installed.json"
python3 scripts/sdk.py "$project/kit.tar.gz" --audit "$project/sdk" "${args[@]}" > "$project/audit.json"
demo=examples/rig-view
out=target/rig-view
mkdir -p "$project/$demo" "$project/$out/web"
cp "$demo"/*.{blood,c,h} "$demo"/{app.js,index.html,compact.js,compact.html,dense.js,check_compact.py,check_dense.py,lamp_reference.py,check_spot.py,check_many.py,check_full.py,knight.py,native.sh,check_web.py} "$project/$demo/"
if [[ -f target/Knight.glb ]]; then cp target/Knight.glb "$project/target/"; fi
cd "$project"
python3 - <<'PY'
import json
from pathlib import Path
packages=json.loads(Path("sdk/sdk.lock.json").read_text())["packages"]
members=["examples/rig-view"]+["sdk/"+p["path"] for p in packages.values()]
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25", members:'+json.dumps(members)+'}')
PY
blood check
blood test
blood build rig_view --target wasm32-unknown-unknown --emit cdylib -o "$out/web/rig.wasm"
blood build rig_view --emit cdylib --emit-header "$out/rig.h" -o "$out/librig.so"
# Preserve native.sh's normal source paths within this independent install.
ln -s sdk/backends backends
ln -s sdk/vendor vendor
cp "$demo"/{index.html,app.js,compact.html,compact.js,dense.js} backends/gfx-web/lit.{js,wgsl} "$out/web/"
mode=morph
if [[ ${1:-} == --frames ]]; then mode=frames; export RIG_FRAMES=1; fi
if [[ ${1:-} == --paint ]]; then mode=paint; export RIG_PAINT=1; fi
if [[ ${1:-} == --many || ${1:-} == --full ]]; then
  python3 "$demo/knight.py" --paint
  mkdir -p "$out/many"
  RIG_PAINT=1 RIG_LOW=1 "$demo/native.sh" --many | tee "$out/many/native.txt"
  python3 -u "$demo/check_many.py"
  if [[ ${1:-} == --full ]]; then
    RIG_PAINT=1 RIG_LOW=1 RIG_FULL=1 "$demo/native.sh" --full | tee "$out/many/full.txt"
    python3 -u "$demo/check_full.py"
  fi
  mkdir -p "$root/$out"
  cp -R "$out/many" "$root/$out/"
  exit
fi
if [[ ${1:-} == --spot ]]; then
  python3 "$demo/knight.py" --paint
  mkdir -p "$out/spot"
  RIG_PAINT=1 RIG_LOW=1 "$demo/native.sh" --spot | tee "$out/spot/native.txt"
  python3 -u "$demo/check_spot.py"
  mkdir -p "$root/$out"
  cp -R "$out/spot" "$root/$out/"
  exit
fi
if [[ ${1:-} == --dynamic ]]; then
  python3 "$demo/knight.py" --morph --mixed
  RIG_MORPH=1 "$demo/native.sh" --dynamic | tee "$out/dynamic-native.txt"
  python3 "$demo/check_compact.py" --dynamic
  mkdir -p "$root/$out"
  cp "$out"/dynamic-* "$root/$out/"
  exit
fi
if [[ ${1:-} == --pixels ]]; then
  python3 "$demo/knight.py" --morph --mixed
else
  python3 "$demo/knight.py" "--$mode"
fi
if [[ ${1:-} == --dense || ${1:-} == --moving || ${1:-} == --pixels ]]; then
  prefix=${1#--}
  RIG_MORPH=1 "$demo/native.sh" "$1" | tee "$out/$prefix-native.txt"
  python3 "$demo/check_dense.py" "$1"
  mkdir -p "$root/$out"
  cp "$out/$prefix"-* "$root/$out/"
  exit
fi
if [[ ${1:-} == --compact ]]; then
  RIG_MORPH=1 "$demo/native.sh" --compact | tee "$out/compact-native.txt"
  python3 "$demo/check_compact.py"
  mkdir -p "$root/$out"
  cp "$out"/compact-* "$root/$out/"
  exit
fi
mkdir -p "$out/$mode-gpu-512"
RIG_LOW=1 RIG_MORPH=1 "$demo/native.sh" | tee "$out/$mode-gpu-512/native.txt"
python3 "$demo/check_web.py" "--$mode" --low --compare
mkdir -p "$root/$out"
cp -R "$out/$mode-gpu-512" "$root/$out/"
