#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target="$PWD/target/physics"
mkdir -p "$target"
stage=$(mktemp -d "$target/sensing.XXXXXXXX")
[[ -n ${KEEP:-} ]] || trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage"/{examples/physics,packages/physics,extras}
cp packages/physics/*.blood "$stage/packages/physics/"
cp -R packages/bbox3d "$stage/packages/"
cp -R packages/physics/sensing "$stage/packages/physics/"
cp -R examples/physics/sensing "$stage/examples/physics/"
cp -R extras/action "$stage/extras/"
echo 'Workspace { members: ["packages/bbox3d","packages/physics","packages/physics/sensing","extras/action","examples/physics/sensing"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test packages/physics/sensing
  blood run scan_demo.main
  blood build scan_demo --emit cdylib -o scan.so
)
if [[ ${1:-} == --web ]]; then
  mkdir -p "$stage/web"
  cp examples/physics/sensing/index.html "$stage/web/"
  cd "$stage"
  blood build scan_demo --target wasm32-unknown-unknown --emit cdylib -o web/scan.wasm
fi
cd "$stage"
python3 examples/physics/sensing/compare.py
if [[ ${1:-} == --web ]]; then
  mkdir -p "$target/sensing"
  cp web/* "$target/sensing/"
  echo "Serve $target/sensing over HTTP"
fi
