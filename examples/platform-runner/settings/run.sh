#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$root"/packages/{input,platform} "$base/model" "$work/"
cd "$work"
members='"input","platform","model"'
if [[ ${1:-check} != headless && ${1:-check} != web ]]; then
    cp -R "$root/backends/platform-native" "$base/cli" .
    members+=',"platform-native","cli"'
fi
if [[ ${1:-check} == headless || ${1:-check} == check ]]; then
    cp -R "$root/backends/headless" "$base/tests" .
    members+=',"headless","tests"'
fi
cat > workspace.blood <<BLOOD
Workspace {
    toolchain:"0.0.25"
    members:[$members]
}
BLOOD
web() {
    cp -R "$base/public" .
    cp "$root/backends/platform-web/host.js" public/
    blood build settings --emit cdylib --target wasm32-unknown-unknown -o public/settings.wasm >&2
}
native() { blood build settings_cli.main -o settings-cli >&2; }
case ${1:-check} in
    headless) blood check; blood test ;;
    web) web; python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public ;;
    check) blood check; blood test; native; web; python3 "$base/check.py" ;;
    *) native; ./settings-cli "$@" ;;
esac
