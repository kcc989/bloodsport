#!/usr/bin/env bash
# Trusted local install. Never modify an existing project or start a persistent server.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
    echo 'Usage: examples/glider/run.sh NEW_DIRECTORY'
    echo 'Build and capture a standalone Linux and Chromium app. See examples/glider/README.md for prerequisites.'
    exit 0
fi
[[ $# == 1 && -n $1 ]] || fail 'Usage: examples/glider/run.sh NEW_DIRECTORY'
[[ ! -e $1 && ! -L $1 ]] || fail 'Choose a new project directory.'
project=$(realpath -m -- "$1")
root=$(cd "$(dirname "$0")/../.." && pwd -P)
[[ "$project/" != "$root/"* ]] || fail 'Choose a destination outside the SDK checkout.'
source "$root/scripts/conformance/linux-host.sh"
cd "$root"
timeout 520s python3 scripts/conformance/build.py examples/glider "$project"
cd "$project"
timeout 120s blood test app
timeout 120s python3 check.py .
printf 'Verified Land and Relaunch. Open %s/report.json and the paired PNGs.\n' "$project"
printf 'To serve the viewer run python3 -m http.server 8000 --bind 127.0.0.1 --directory %q\n' "$project/web"
