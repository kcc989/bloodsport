#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=$PWD/target/physics
stage=$(mktemp -d "$target/long.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
demo=examples/physics/endurance
mkdir -p "$stage/$demo" "$stage/packages/physics" "$target/endurance"
cp packages/physics/*.blood "$stage/packages/physics/"
cp -R packages/bbox3d "$stage/packages/"
cp "$demo"/*.blood "$stage/$demo/"
echo 'Workspace { members: ["packages/bbox3d","packages/physics","examples/physics/endurance"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood build endurance --emit cdylib -o "$target/endurance/long.so")
if [[ ${1:-} == --web ]]; then
  cp "$demo/clock.web" "$stage/$demo/clock.blood"
  sed -i "s/{ physics.Solver }/{ physics.Solver, Clock }/g" "$stage/$demo/run.blood" "$stage/$demo/activation.blood"
  (cd "$stage" && blood build endurance --target wasm32-unknown-unknown --emit cdylib -o "$target/endurance/long.wasm")
fi
