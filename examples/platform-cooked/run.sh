#!/usr/bin/env bash
set -euo pipefail
mode=${1:-check}
case "$mode" in
    native|restart|window) directory=$(cd -- "${2:?Supply a trusted cooked directory}" && pwd -P) ;;
    web|check|render-check) ;;
    *) echo "Usage: $0 [check|render-check|web|window DIR|native DIR|restart DIR]" >&2; exit 2 ;;
esac
if [[ $mode == window || $mode == render-check ]]; then
    export WGPU_HOME=$(realpath "${WGPU_HOME:?Set WGPU_HOME to an extracted wgpu-native 29 release}")
    export LD_LIBRARY_PATH="$WGPU_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
export BLOOD=$(realpath "$blood")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R packages/{assets,platform,input,gfx,animation} backends/{platform-native,bloodshot-core} examples/platform-cooked/{session,native,web} "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25", members:["gfx","animation","assets","platform","input","platform-native","bloodshot-core","session","native","web"]}' >workspace.blood
# The wasm-ld import flag is invalid for native tests and static archives.
sed "/common:Link/d" "$root/examples/platform-cooked/web/package.blood" >web/package.blood
"$BLOOD" check
if [[ $mode == *check ]]; then "$BLOOD" test; fi
if [[ $mode == window || $mode == render-check ]]; then
    "$BLOOD" build stream_web --emit staticlib --emit-header preview.h -o libpreview.a
    "$root/examples/platform-cooked/native/link.sh"
    if [[ $mode == window ]]; then
        (cd "$directory"; "$work/viewer")
        exit
    fi
fi
if [[ $mode != web ]]; then
    "$BLOOD" build stream_native.main -o reader
    if [[ $mode != *check ]]; then
        (cd "$directory"; printf '%s' "$mode" | "$work/reader")
        exit
    fi
fi
cp "$root/examples/platform-cooked/web/package.blood" web/package.blood
mkdir public
cp web/{inspect.js,index.html,preview.js} "$root"/backends/gfx-web/list.{js,wgsl} "$root/backends/platform-web/host.js" public/
"$BLOOD" build stream_web --target wasm32-unknown-unknown --emit cdylib -o public/reader.wasm
if [[ $mode == web ]]; then
    python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
else
    python3 "$root/examples/skin/fixture.py" input.glb
    python3 "$root/examples/assets/cook.py" input.glb cooked --node 0 --clip 0
    if [[ $mode == render-check ]]; then
        export COOKED_RENDER=1
        xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'COOKED_XVFB=$DISPLAY python3 "$1"' sh "$root/examples/platform-cooked/check_window.py"
    fi
    python3 "$root/examples/platform-cooked/check.py" "$work" "$work/cooked"
fi
