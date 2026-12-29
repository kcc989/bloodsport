#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
if [[ $# -gt 1 || ( $# == 1 && $1 != --installed-check && $1 != --web ) ]]; then
    echo "Usage: $0 [--installed-check|--web]" >&2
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
cp -R "$sdk/packages/input" "$base/app" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","app"]}' >workspace.blood
blood check
blood test
blood build pair_demo --emit staticlib --emit-header pair.h -o libpair.a
host="$sdk/backends/platform-native"
"${CC:-cc}" -Wall -Wextra -Werror -I. -I"$host" "$base/native.c" "$host/window.c" libpair.a -lSDL2 -lm -lpthread -ldl -o probe
SDL_VIDEODRIVER=dummy ./probe >native.bsir
./probe replay <native.bsir
mkdir public
cp "$sdk/backends/platform-web/host.js" "$base/index.html" public/
blood build pair_demo --target wasm32-unknown-unknown --emit cdylib -o public/pair.wasm
if [[ ${1:-} == --web ]]; then
    python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
else
    python3 "$base/check.py"
fi
