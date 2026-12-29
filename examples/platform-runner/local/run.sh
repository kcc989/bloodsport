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
cp -R "$sdk"/packages/{input,platform} "$base/../model" "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["input","platform","model"]}' > workspace.blood
blood check
blood test
blood build runner --emit staticlib -o librunner.a --emit-header runner.h
host="$sdk/backends/platform-native"
"${CC:-cc}" -Wall -Wextra -Werror -I. -I"$host" "$base/local.c" "$host/window.c" librunner.a -lSDL2 -lm -lpthread -ldl -o local
mkdir public
cp "$sdk/backends/platform-web/host.js" "$base/index.html" public/
blood build runner --target wasm32-unknown-unknown --emit cdylib -o public/runner.wasm
xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" env SDL_VIDEODRIVER=x11 ./local >native.txt
python3 "$base/check.py"
