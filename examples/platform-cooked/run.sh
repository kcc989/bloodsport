#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
mode=${1:-check}
case "$mode" in
    native|restart|window|pinned|resume) directory=$(cd -- "${2:?Supply a trusted cooked directory}" && pwd -P) ;;
    web|check|render-check|installed-check) ;;
    *) echo "Usage: $0 [check|installed-check|render-check|web|window DIR [SHA256]|native DIR|restart DIR|pinned DIR SHA256|resume DIR SHA256]" >&2; exit 2 ;;
esac
if [[ $mode == window || $mode == render-check ]]; then
    export WGPU_HOME=$(realpath "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}")
fi
if [[ ( $mode == pinned || $mode == resume || ( $mode == window && $# -ge 3 ) ) && ! ${3:-} =~ ^[0-9a-f]{64}$ ]]; then
    echo "Expected 64 lowercase hex digits for manifest SHA-256" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
export BLOOD=$(realpath "$blood")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sdk=$root
if [[ $mode == installed-check || $mode == render-check ]]; then
    sdk=$work/sdk
    selection=(--package assets --package platform_native --package platform_web --package gfx --gfx-adapter indexed --gfx-adapter window --package animation)
    tools/cli/bloodsport kit "$work/hosts.tar.gz" --with-hosts
    tools/cli/bloodsport kit "$work/hosts.tar.gz" --install "$sdk" "${selection[@]}"
    tools/cli/bloodsport kit "$work/hosts.tar.gz" --audit "$sdk" "${selection[@]}"
fi
cp -R "$sdk"/packages/{assets,platform,input,gfx,animation} "$sdk/backends/bloodshot-core" \
    "$sdk/backends/platform-native" examples/platform-cooked/{session,native,web} "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25", members:["gfx","animation","assets","platform","input","platform-native","bloodshot-core","session","native","web"]}' >workspace.blood
# The wasm-ld import flag is invalid for native tests and static archives.
sed "/common:Link/d" "$root/examples/platform-cooked/web/package.blood" >web/package.blood
"$BLOOD" check
if [[ $mode == *check ]]; then "$BLOOD" test; fi
if [[ $mode == window || $mode == render-check ]]; then
    cp -R "$root/examples/platform-cooked/window" viewer-package
    for name in batch preview; do
        # A Blood program cannot call an exported function.
        sed '/^@export/d;s/^namespace stream_web$/namespace viewer/;s/^priv fn prepare/fn prepare/' "web/$name.blood" >"viewer-package/$name.blood"
    done
    cp "$sdk/backends/gfx-web/list.wgsl" .
    bash "$sdk/backends/gfx-native/build.sh" viewer viewer.main "$sdk"/packages/{assets,platform,input,gfx,animation} \
        "$sdk"/backends/{bloodshot-core,platform-native,gfx-window} session viewer-package
    if [[ $mode == window ]]; then
        (cd "$directory"; "$work/viewer" "$work/list.wgsl" ${3:+"$3"})
        exit
    fi
fi
if [[ $mode != web ]]; then
    "$BLOOD" build stream_native.main -o reader
    if [[ $mode != *check ]]; then
        if [[ $mode == pinned ]]; then mode=$3; elif [[ $mode == resume ]]; then mode="resume:$3"; fi
        (cd "$directory"; printf '%s' "$mode" | "$work/reader")
        exit
    fi
fi
cp "$root/examples/platform-cooked/web/package.blood" web/package.blood
mkdir public
cp web/{inspect.js,index.html,preview.js} "$sdk"/backends/gfx-web/list.{js,wgsl} "$sdk/backends/platform-web/host.js" public/
"$BLOOD" build stream_web --target wasm32-unknown-unknown --emit cdylib -o public/reader.wasm
if [[ $mode == web ]]; then
    python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
else
    python3 "$root/examples/skin/fixture.py" input.glb
    python3 "$root/examples/assets/cook.py" input.glb cooked --node 0 --clip 0
    if [[ $mode == render-check ]]; then
        export COOKED_RENDER=1
        python3 "$root/examples/platform-cooked/variant.py"
        python3 "$root/examples/assets/cook.py" variant.glb variant --node 0 --clip 0
        xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c 'COOKED_XVFB=$DISPLAY SDL_VIDEODRIVER=x11 python3 "$1"' sh "$root/examples/platform-cooked/check_window.py"
    fi
    python3 "$root/examples/platform-cooked/check.py" "$work" "$work/cooked"
fi
