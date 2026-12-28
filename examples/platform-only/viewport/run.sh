#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$root"/packages/{input,platform} "$base/model" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","model"]}' > workspace.blood
case ${1:-check} in
    headless|check) blood check; blood test ;;
esac
case ${1:-check} in
    native|regions|check|wayland)
        blood build view_demo --emit staticlib -o libview.a --emit-header view.h
        host="$root/backends/platform-native"
        "${CC:-cc}" -I. -I"$host" "$base/native.c" "$host/window.c" libview.a -lSDL2 -lm -lpthread -ldl -o view
        if [[ ${1:-check} == check ]]; then
            "${CC:-cc}" -I. -I"$host" "$base/delay.c" "$host/window.c" libview.a -lSDL2 -lm -lpthread -ldl -o delay
            SDL_VIDEODRIVER=dummy ./delay > delayed.txt
        fi
        if [[ ${1:-check} == regions || ${1:-check} == check ]]; then
            "${CC:-cc}" -I. -I"$host" "$base/regions.c" "$host/window.c" libview.a -lSDL2 -lm -lpthread -ldl -o regions
            if [[ ${1:-check} == regions ]]; then ./regions; fi
        fi
        if [[ ${1:-check} == native ]]; then ./view; fi
        ;;
esac
case ${1:-check} in
    check|wayland)
        xvfb-run -a -n "$((300 + $$ % 10000))" -s '-screen 0 1024x768x24 -noreset' bash "$base/display.sh" "${1:-check}" ;;
esac
case ${1:-check} in
    check|web)
        cp -R "$base/public" .
        cp "$root/backends/platform-web/host.js" public/
        blood build view_demo --emit cdylib --target wasm32-unknown-unknown -o public/view.wasm
        if [[ ${1:-check} == web ]]; then
            python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
        else
            python3 "$base/browser.py"
        fi ;;
    native|regions|headless|wayland) ;;
    *) echo "usage: $0 [check|headless|native|regions|web|wayland]" >&2; exit 2 ;;
esac
