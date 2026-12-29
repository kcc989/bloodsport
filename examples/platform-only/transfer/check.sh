#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
if [[ $# -gt 0 && ( $# != 1 || $1 != --installed-check ) ]]; then
    if [[ $# != 2 || $1 != --poll ]]; then echo "Usage: $0 [--poll DIRECTORY|--installed-check]" >&2; exit 2; fi
    directory=$(cd -- "$2" && pwd -P)
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sdk=$root
if [[ ${1:-} == --installed-check ]]; then
    sdk=$work/sdk
    selection=(--package platform_native --package platform_web)
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --with-hosts
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --install "$sdk" "${selection[@]}"
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --audit "$sdk" "${selection[@]}"
fi
cp -R "$sdk"/packages/{input,platform} "$sdk/backends/platform-native" "$base"/{app,tuning,poller} "$work/"
cp "$sdk/backends/platform-web/host.js" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","platform-native","app","tuning","poller"]}' >workspace.blood
if [[ $# == 2 ]]; then
    blood build poller.main -o poller-cli
    echo 'Press Enter to poll tuning.txt. Send EOF to close.' >&2
    (cd "$directory" && "$work/poller-cli")
    exit 0
fi
blood check
blood test
blood build transfer_probe.main -o read
blood build poller.main -o poller-cli
blood build tuning --target wasm32-unknown-unknown --emit cdylib -o tuning.wasm
python3 "$base/check.py"
