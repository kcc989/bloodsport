#!/usr/bin/env bash
# No window server or physical input required. Uses a disposable loopback port.
set -euo pipefail
cd "$(dirname "$0")/../.."
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET
examples/platform-only/check-native.sh
node examples/platform-only/tests/pads.mjs
BS_TEST_CLIPBOARD=1 BS_NATIVE_FILES=1 python3 scripts/check-platform.py
if [[ ${1:-} == --x11 ]]; then
    xvfb-run -a -s "-screen 0 1024x768x24" sh -c \
        'PLATFORM_XVFB=$DISPLAY python3 examples/platform-only/tests/text_x11.py'
fi
