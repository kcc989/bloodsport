#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."
root=$PWD
WGPU_HOME=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
export WGPU_HOME
demo=$root/examples/draw/field
export PATH="$root/.tools/blood:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/field" "$stage/stride"
cp "$demo"/*.blood "$stage/field/"
rm "$stage/field/exports.blood"
# A Blood program cannot call an exported function.
sed '/^@export/d' "$demo/stride/main.blood" > "$stage/stride/plan.blood"
sed 's/^namespace field$/namespace stride/' "$demo/native/kit.blood" > "$stage/stride/kit.blood"
cp "$demo"/stride/native/*.blood "$stage/stride/"
bash backends/gfx-native/build.sh target/stride/native stride.main \
  packages/{gfx,animation,assets} backends/bloodshot-core "$stage"/{field,stride}
cd target/stride
./native cpu web
./native gpu web
