#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
target=$PWD/target/physics
mkdir -p "$target"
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
  # The page gives the clock, so everything that reads it names it.
  sed -i 's/-> u32/-> u32 needs { Clock }/' "$stage/$demo/run.blood"
  sed -i 's/-> bool$/-> bool needs { Clock }/; s/-> u32 {/-> u32 needs { Clock } {/' "$stage/$demo/activation.blood"
  sed -i 's/Ffi { symbols/Ffi { common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }, symbols/' "$stage/$demo/package.blood"
  (cd "$stage" && blood build endurance --target wasm32-unknown-unknown --emit cdylib -o "$target/endurance/long.wasm")
fi
