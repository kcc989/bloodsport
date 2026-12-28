#!/usr/bin/env bash
# Isolate these package manifests until they join the root workspace.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir -p packages backends examples
cp -R "$root"/packages/{platform,input} packages/
cp -R "$root"/backends/{headless,platform-native,platform-web} backends/
cp -R "$root"/examples/platform-only examples/
cat >workspace.blood <<'WORKSPACE'
Workspace {
    toolchain: "0.0.25"
    members: [
        "packages/platform", "packages/input", "backends/headless",
        "backends/platform-native", "backends/platform-web", "examples/platform-only",
        "examples/platform-only/replay", "examples/platform-only/services"
    ]
}
WORKSPACE
case "${1:-test}" in
    test)
        blood check
        blood test
        ;;
    services)
        blood build platform_services.main -o "$work/services"
        "$work/services"
        ;;
    replay|samples|gestures|actions|legacy|pack|checked)
        blood build input_playback.main -o "$work/replay" >&2
        if [[ $1 == replay ]]; then "$work/replay"; else "$work/replay" "--$1"; fi
        ;;
    native)
        blood build platform_only.main -o "$work/probe"
        "$work/probe"
        ;;
    web)
        mkdir public
        cp examples/platform-only/index.html backends/platform-web/host.js public/
        blood build platform_web --emit cdylib --target wasm32-unknown-unknown -o public/button.wasm
        python3 -m http.server "${PORT:-8080}" --directory public --bind 127.0.0.1
        ;;
    *) echo "Usage: $0 [test|native|web|replay|samples|gestures|actions|legacy|pack|checked|services]" >&2; exit 2 ;;
esac
