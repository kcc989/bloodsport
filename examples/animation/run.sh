#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
blood=${BLOOD:-"$PWD/.tools/blood/blood"}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 backends/bloodshot-core/verify.py
cp -R backends/bloodshot-core "$stage/bloodshot"
cp -R packages/animation packages/assets packages/gfx "$stage/"
cp -R examples/animation "$stage/demo"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot", "assets", "animation", "gfx", "demo"] }' > "$stage/workspace.blood"
cd "$stage"
"$blood" check
"$blood" test
"$blood" build demo -o "$stage/rig-demo"
"$stage/rig-demo"
