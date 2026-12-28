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
    python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --with-hosts
    python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --install "$sdk" "${selection[@]}"
    python3 "$root/scripts/sdk.py" "$work/kit.tar.gz" --audit "$sdk" "${selection[@]}"
fi
cp -R "$sdk"/packages/{input,platform} "$sdk"/backends/{platform-native,platform-web} "$base/app" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","platform-native","platform-web","app"]}' >workspace.blood
blood check
blood test
blood build pointer_probe.main -o probe
host=platform-native
"${CC:-cc}" -Wall -Wextra -Werror -I"$host" "$base/cursor.c" "$host/window.c" -lSDL2 -o cursor
"${CC:-cc}" -Wall -Wextra -Werror -I"$host" "$base/focus.c" "$host/window.c" -lSDL2 -o focus
xvfb-run -a -n "$((200 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c 'export PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11; xwininfo -root >/dev/null && ./cursor && ./focus && python3 "$1"' sh "$base/x11.py"
if [[ ${WESTON_CHECK:-0} == 1 ]]; then
    mkdir nested
    cp focus nested/probe
    (cd nested && xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" bash "$base/../fullscreen/weston.sh")
fi
mkdir public
cp platform-web/host.js "$base"/{index.html,focus.html} public/
blood build platform_web --target wasm32-unknown-unknown --emit cdylib -o public/host.wasm
python3 "$base/check.py"
xvfb-run -a -n "$((200 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c 'PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11 python3 "$1"' sh "$base/focus.py"
