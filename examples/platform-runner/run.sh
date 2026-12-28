#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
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
        "examples/platform-runner/save","examples/platform-runner/model","examples/platform-runner/native","examples/platform-runner/replay"]
}
WORK
build_save() { blood build runner_save.main -o save >&2; }
native() { blood build runner_native.main -o native >&2; }
replay() { blood build runner_replay.main -o replay >&2; }
web() {
    cp "$base"/index.html "$root"/backends/platform-web/host.js public/
    blood build runner --emit cdylib --target wasm32-unknown-unknown -o public/runner.wasm
}
profile() {
    [[ -f "$1" ]] || return 1
    local n
    n=$(wc -c < "$1")
    [[ $n -eq 40 || $n -eq 104 || $n -eq 188 ]]
}
case ${1:-check} in
    replace)
        [[ $# == 2 ]] || exit 2
        build_save
        "$work/save" --replace "$2" ;;
    save)
        [[ $# == 2 ]] || exit 2
        build_save
        "$work/save" "$2" ;;
    context) replay; printf '\003' | "$work/replay" ;;
    pad) replay; printf '\002' | "$work/replay" ;;
    native)
        native
        cd "$caller"
        if [[ $# == 2 ]]; then
            profile "$2"
            "$work/native" < "$2"
        else "$work/native" </dev/null; fi ;;
    export)
        replay
        [[ ${#2} == 3 ]]
        printf %s "$2" | "$work/replay" ;;
    replay)
        replay
        cd "$caller"
        profile "$2" && [[ -f "$3" ]] || exit 2
        cat -- "$2" "$3" | "$work/replay" ;;
    web) web; python3 -m http.server "${PORT:-8080}" --directory public --bind 127.0.0.1 ;;
    bench) web; node "$base/bench.mjs" ;;
    targets)
        for target in macos-arm64 windows-x64; do
            blood build runner_native.main --target "$target" --emit ir -o "$target"
            grep "^target:" "$target/MANIFEST.txt"
        done ;;
    check)
        blood check
        blood test
        build_save
        native
        replay
        web
        "${CC:-clang}" -std=c11 -Wall -Wextra -Werror -Ibackends/platform-native \
            "$base/controller.c" backends/platform-native/window.c -lSDL2 -o controller
        xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c 'PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11 python3 "$1"' sh "$base/check.py" ;;
    *) exit 2 ;;
esac
