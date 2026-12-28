#!/usr/bin/env bash
set -euo pipefail
mode=${1:-check}
case "$mode" in
    native|restart) directory=$(cd -- "${2:?Supply a trusted cooked directory}" && pwd -P) ;;
    web|check) ;;
    *) echo "Usage: $0 [check|web|native DIR|restart DIR]" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
export BLOOD=$(realpath "$blood")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R packages/{assets,platform,input} backends/{platform-native,bloodshot-core} examples/platform-cooked/{session,native,web} "$work/"
cd "$work"
echo 'Workspace {toolchain:"0.0.25", members:["assets","platform","input","platform-native","bloodshot-core","session","native","web"]}' >workspace.blood
"$BLOOD" check
if [[ $mode == check ]]; then "$BLOOD" test; fi
if [[ $mode != web ]]; then
    "$BLOOD" build stream_native.main -o reader
    if [[ $mode != check ]]; then
        (cd "$directory"; printf '%s' "$mode" | "$work/reader")
        exit
    fi
fi
mkdir public
cp web/{inspect.js,index.html} "$root/backends/platform-web/host.js" public/
"$BLOOD" build stream_web --target wasm32-unknown-unknown --emit cdylib -o public/reader.wasm
if [[ $mode == web ]]; then
    python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public
else
    python3 "$root/examples/skin/fixture.py" input.glb
    python3 "$root/examples/assets/cook.py" input.glb cooked --node 0 --clip 0
    python3 "$root/examples/platform-cooked/check.py" "$work" "$work/cooked"
fi
