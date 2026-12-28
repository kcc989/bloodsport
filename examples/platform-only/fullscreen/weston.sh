#!/usr/bin/env bash
set -euo pipefail
unset WAYLAND_SOCKET WAYLAND_DISPLAY
export XDG_RUNTIME_DIR="$PWD/runtime" WAYLAND_DISPLAY=view-test SDL_VIDEODRIVER=wayland
mkdir -m700 "$XDG_RUNTIME_DIR"
weston -B x11 --width=800 --height=600 --shell=kiosk-shell.so --renderer=pixman \
    --no-config -S "$WAYLAND_DISPLAY" --idle-time=0 &
server=$!
trap 'kill "$server" 2>/dev/null || true; wait "$server" || true' EXIT
for i in {1..100}; do
    kill -0 "$server"
    [[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]] && break
    sleep .1
done
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
./probe
