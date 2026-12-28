#!/usr/bin/env bash
set -euo pipefail
# Python probes use assertions for conformance and teardown checks.
unset PYTHONOPTIMIZE
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

sdk=$work/sdk
selection=(--package platform_native --package platform_web)
python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --with-hosts
python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --install "$sdk" "${selection[@]}"
python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --audit "$sdk" "${selection[@]}"
cp -R "$sdk"/packages/{input,platform} "$sdk"/backends/{platform-native,platform-web} "$base/app" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","platform-native","platform-web","app"]}' >workspace.blood
blood check
blood test
blood build contract_probe.main -o probe
"${CC:-cc}" -Wall -Wextra -Werror -Iplatform-native "$base/events.c" platform-native/window.c -lSDL2 -o events
"${CC:-cc}" -std=c11 -pthread -Wall -Wextra -Werror -Iplatform-native "$base/../tests/export.c" platform-native/files.c -o export-probe
mkdir scratch
(cd scratch && ../export-probe)
xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" -n "$((300 + $$ % 10000))" sh -c 'export PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11; xwininfo -root >/dev/null && ./events && python3 "$1"' sh "$base/x11.py"
mkdir public
cp platform-web/host.js "$base"/{index.html,events.js,grants.js} public/
blood build platform_web --target wasm32-unknown-unknown --emit cdylib -o public/host.wasm
python3 "$base/check.py"
