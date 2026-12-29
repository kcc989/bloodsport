#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE CDPATH
if (( $# )); then echo "Usage: $0" >&2; exit 2; fi
base=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$base/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
app="$work/Pulse app"
"$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --with-hosts
"$base/stage.sh" "$app" --kit "$work/kit.tar.gz"
printf J6 >"$app/pulse.cfg"
CHROMIUM="${CHROMIUM:-/usr/bin/chromium}" "$app/run.sh" check
(
    cd "$app"
    host=sdk/backends/platform-native
    blood build pulse_bridge --emit staticlib --emit-header pulse.h -o libpulse.a
    "${CC:-cc}" -Wall -Wextra -Werror -I. -I"$host" "$base/controls.c" "$host/window.c" \
        libpulse.a -lSDL2 -lm -lpthread -ldl -o controls
    SDL_VIDEODRIVER=dummy ./controls
)
printf J6 | cmp - "$app/pulse.cfg"
cmp "$app/sdk/backends/platform-web/host.js" "$app/public/host.js"
"$root/tools/cli/bloodsport" kit "$work/kit.tar.gz" --audit "$app/sdk" \
    --package headless --package platform_native --package platform_web
echo 'Installed Pulse passed with the remap intact and SDK unchanged'
