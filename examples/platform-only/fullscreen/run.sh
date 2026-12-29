#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
if [[ $# -gt 1 || ( $# == 1 && $1 != --installed-check ) ]]; then
    echo "Usage: $0 [--installed-check]" >&2
    exit 2
fi
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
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
cp -R "$sdk"/packages/{input,platform} "$sdk"/backends/{platform-native,platform-web} "$base/app" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","platform-native","platform-web","app"]}' >workspace.blood
blood check
blood test
blood build fullscreen_probe.main -o probe
xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" env SDL_VIDEODRIVER=x11 ./probe >x11.log || { cat x11.log; exit 1; }
grep Desktop x11.log
if [[ ${WESTON_CHECK:-0} == 1 ]]; then
    xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" bash "$base/weston.sh" >wayland.log || { cat wayland.log; exit 1; }
    grep Externally wayland.log
fi
mkdir public
cp platform-web/host.js "$base/index.html" public/
blood build platform_web --target wasm32-unknown-unknown --emit cdylib -o public/host.wasm
python3 "$base/check.py"
