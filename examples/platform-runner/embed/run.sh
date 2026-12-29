#!/usr/bin/env bash
set -euo pipefail
# Python probes use assertions for conformance and teardown checks.
unset PYTHONOPTIMIZE
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
if (( $# > 1 )); then
    echo "Expected a single mode" >&2
    exit 2
fi
case ${1:-} in
    --installed-all)
        revision=$(git -C "$root" rev-parse HEAD)
        "$root/examples/platform-only/contract/run.sh"
        "$base/../external/check-installed.sh"
        "$base/run.sh" --installed-check
        "$base/run.sh" --installed-soak
        if [[ $(git -C "$root" rev-parse HEAD) != "$revision" ]]; then
            echo "Checkout changed during platform validation" >&2
            exit 1
        fi
        echo "Installed platform contract, starter, embedding and soak passed at $revision"
        exit 0 ;;
    ""|--web|--installed-check|--installed-soak) ;;
    *) echo "Usage: $0 [--web|--installed-check|--installed-soak|--installed-all]" >&2; exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sdk=$root
if [[ ${1:-} == --installed-check || ${1:-} == --installed-soak ]]; then
    sdk=$work/sdk
    selection=(--package platform_native --package platform_web --package audio_sdl --package bloodsport.audio --package gfx --gfx-adapter indexed)
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --with-hosts
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --install "$sdk" "${selection[@]}"
    "$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --audit "$sdk" "${selection[@]}"
fi
cp -R "$sdk"/packages/{input,platform} "$work/"
cp -R "$base"/../external/{bridge,model} "$work/"
if [[ ${1:-} == --installed-soak ]]; then
    cp -R "$base"/../../platform-only/transfer/tuning "$work/"
    cp "$base"/reload/{package.blood,reload.blood} "$work/bridge/"
fi
cd "$work"
if [[ ${1:-} == --installed-soak ]]; then
    echo 'Workspace {toolchain:"0.0.25",members:["input","platform","model","bridge","tuning"]}' >workspace.blood
else
    echo 'Workspace {toolchain:"0.0.25",members:["input","platform","model","bridge"]}' >workspace.blood
fi
blood check
blood test
blood build pulse_bridge --emit staticlib --emit-header pulse.h -o libpulse.a
host="$sdk/backends/platform-native"
"${CC:-cc}" -Wall -Wextra -Werror -I. -I"$host" "$base/native.c" "$host/window.c" libpulse.a -lSDL2 -lm -lpthread -ldl -o probe
SDL_VIDEODRIVER=dummy ./probe
"${CC:-cc}" -Wall -Wextra -Werror -I. -I"$host" "$base/cooperate.c" "$host/window.c" "$sdk/backends/audio-sdl/queue.c" libpulse.a -lSDL2 -lm -lpthread -ldl -o cooperate
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy ./cooperate
mkdir public
cp "$sdk/backends/platform-web/host.js" "$base"/{index.html,app.js,probe.js,gpu.js,gpu-probe.js,cooperate.js,cooperate.html} public/
cp "$sdk"/backends/gfx-web/list.{js,wgsl} public/
cp "$sdk"/backends/audio-web/{output,queue-processor}.mjs public/
blood build pulse_bridge --target wasm32-unknown-unknown --emit cdylib -o public/pulse.wasm
if [[ ${1:-} == --installed-soak ]]; then
    cp "$base/soak.js" public/
    "${CC:-cc}" -O2 -Wall -Wextra -Werror -I. -I"$host" "$base/soak.c" "$host/window.c" "$host/files.c" libpulse.a -lSDL2 -lm -lpthread -ldl -o soak
    xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" \
        env SDL_VIDEODRIVER=x11 SDL_FRAMEBUFFER_ACCELERATION=0 python3 "$base/soak.py"
elif [[ ${1:-} == --web ]]; then
    python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
else
    python3 "$base/check.py"
fi
