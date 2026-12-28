#!/usr/bin/env bash
# Always start a private virtual display. No events go to an existing session.
set -euo pipefail
cd "$(dirname "$0")/../.."
xvfb-run -a -s "-screen 0 1024x768x24" bash -eu <<'RUN'
unset WAYLAND_SOCKET
export RIG_XVFB=$DISPLAY RIG_WESTON=1 WAYLAND_DISPLAY=rig-test
XDG_RUNTIME_DIR=$(mktemp -d)
export XDG_RUNTIME_DIR
weston -B x11 --width=960 --height=540 --shell=kiosk-shell.so --renderer=pixman \
    --no-config -S "$WAYLAND_DISPLAY" --idle-time=0 &
server=$!
trap 'kill "$server" 2>/dev/null || true; wait "$server" || true; rm -rf "$XDG_RUNTIME_DIR"' EXIT
for i in {1..100}; do
    kill -0 "$server"
    [[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] && break
    sleep .1
done
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
python3 examples/rig-view/check_x11.py
RUN
