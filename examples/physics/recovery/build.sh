#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=$PWD/target/physics
mkdir -p "$target"
stage=$(mktemp -d "$target/recovery.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
demo=examples/physics/recovery
mkdir -p "$stage/$demo" "$stage/packages/physics" "$target/recovery"
cp packages/physics/*.blood "$stage/packages/physics/"
cp -R packages/bbox3d "$stage/packages/"
cp "$demo"/*.blood "$stage/$demo/"
echo 'Workspace { members: ["packages/bbox3d","packages/physics","examples/physics/recovery"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood build recovery --emit cdylib -o "$target/recovery/recovery.so")
if [[ ${1:-} == --web ]]; then
  (cd "$stage" && blood build recovery --target wasm32-unknown-unknown --emit cdylib -o "$target/recovery/recovery.wasm")
fi
