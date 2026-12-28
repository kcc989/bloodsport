#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
base=$root/examples/platform-runner
caller=$PWD
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir packages backends examples public
cp -R "$root"/packages/{platform,input} packages/
cp -R "$root"/backends/platform-native backends/
cp -R "$base" examples/
cat >workspace.blood <<'WORK'
Workspace {
    toolchain:"0.0.25"
    members:["packages/input","packages/platform","backends/platform-native",
        "examples/platform-runner/model","examples/platform-runner/native","examples/platform-runner/replay"]
}
WORK
native() { blood build runner_native.main -o native >&2; }
replay() { blood build runner_replay.main -o replay >&2; }
web() {
    cp "$base"/index.html "$root"/backends/platform-web/host.js public/
    blood build runner --emit cdylib --target wasm32-unknown-unknown -o public/runner.wasm
}
case ${1:-check} in
    native)
        native
        cd "$caller"
        if [[ $# == 2 ]]; then
            [[ -f "$2" && $(wc -c < "$2") -eq 40 ]]
            "$work/native" < "$2"
        else "$work/native" </dev/null; fi ;;
    export)
        replay
        [[ ${#2} == 3 ]]
        printf %s "$2" | "$work/replay" ;;
    replay)
        replay
        cd "$caller"
        [[ -f "$2" && -f "$3" && $(wc -c < "$2") -eq 40 ]]
        cat -- "$2" "$3" | "$work/replay" ;;
    web) web; python3 -m http.server "${PORT:-8080}" --directory public --bind 127.0.0.1 ;;
    targets)
        for target in macos-arm64 windows-x64; do
            blood build runner_native.main --target "$target" --emit ir -o "$target"
            grep "^target:" "$target/MANIFEST.txt"
        done ;;
    check)
        blood check
        blood test
        native
        replay
        web
        xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'PLATFORM_XVFB=$DISPLAY python3 "$1"' sh "$base/check.py" ;;
    *) exit 2 ;;
esac
