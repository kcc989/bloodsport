#!/usr/bin/env bash
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$root"/packages/{input,platform} "$root/backends/platform-native" "$base/app" "$work/"
cp "$root/backends/platform-web/host.js" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","platform-native","app"]}' >workspace.blood
blood check
blood test
blood build transfer_probe.main -o read
python3 "$base/check.py"
