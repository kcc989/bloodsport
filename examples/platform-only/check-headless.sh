#!/usr/bin/env bash
# No window server or physical input required. Uses a disposable loopback port.
set -euo pipefail
unset PYTHONOPTIMIZE
if [[ $# -gt 1 || ( $# == 1 && $1 != --x11 ) ]]; then
    echo "Usage: $0 [--x11]" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET
examples/platform-only/check-native.sh
node examples/platform-only/tests/pads.mjs
BS_TEST_CLIPBOARD=1 BS_NATIVE_FILES=1 python3 scripts/check-platform.py
if [[ ${1:-} == --x11 ]]; then
    xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c \
        'PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11 python3 examples/platform-only/tests/text_x11.py'
fi
