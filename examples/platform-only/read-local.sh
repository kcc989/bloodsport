#!/usr/bin/env bash
# Only stdout bytes from the selected asset go into a downstream decoder.
set -euo pipefail
dir=$(cd -- "${1:?Supply a trusted asset directory}" && pwd)
key=${2:?Supply one relative asset key}
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R packages/{input,platform} backends/platform-native "$work/"
mkdir "$work/probe"
cp examples/platform-only/tests/read.blood.in "$work/probe/main.blood"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["platform","input","platform-native","probe"] }' >workspace.blood
cat >probe/package.blood <<'PKG'
Package {
    name: "asset_probe"
    entry: "asset_probe.main"
    caps: [.Stdio, .Clock]
    deps: [Dep { name: "platform_native", allow_ffi: true }, Dep { name: "platform" }]
}
PKG
blood build asset_probe.main -o "$work/read" >&2
cd "$dir"
printf '%s' "$key" | "$work/read"
