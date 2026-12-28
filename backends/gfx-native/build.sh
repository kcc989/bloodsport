#!/usr/bin/env bash
# Build a native Blood program with this package and bgpu.
# Usage: build.sh OUTPUT ENTRY PACKAGE_FOLDER...
# It keeps its build workspace at OUTPUT-stage, so that Blood compiles only what changed.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
blood=$(realpath "$(command -v "${BLOOD:-blood}")")
mkdir -p "$(dirname "$1")"
output=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")
entry=$2
shift 2
stage=$output-stage
rm -rf "$stage/packages" "$stage/bgpu"
mkdir -p "$stage/packages"
for package in "$here" "$@"; do cp -R "$package" "$stage/packages/"; done
cp -R "$wgpu/packages" "$stage/bgpu"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/*", "bgpu/*"] }' > "$stage/workspace.blood"
cd "$stage"
"$blood" build "$entry" -o "$output" >&2
