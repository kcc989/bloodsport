#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
output=$PWD/target/probe
mkdir -p "$output/web"
project=$(mktemp -d)
trap 'rm -rf "$project"' EXIT
tools/cli/bloodsport kit "$project/sdk.tar.gz"
tools/cli/bloodsport kit "$project/sdk.tar.gz" --install "$project/sdk" --package bs_math --package input
mkdir "$project/app"
cp examples/probe/*.blood "$project/app"
cp examples/probe/index.html "$output/web/"
cd "$project"
echo 'Workspace { toolchain: "0.0.25", members: ["app", "sdk/packages/math", "sdk/packages/input"] }' >workspace.blood
blood check
blood test
blood build probe --emit cdylib --emit-header "$output/probe.h" -o "$output/libprobe.so"
blood build probe --emit cdylib --target wasm32-unknown-unknown -o "$output/web/probe.wasm"
