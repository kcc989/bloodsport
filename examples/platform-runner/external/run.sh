#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
native() { blood build pulse_native.main -o pulse-app; }
web() { blood build pulse --emit cdylib --target wasm32-unknown-unknown -o public/pulse.wasm; }
case "${1:-check}" in
    record|replay) native; ./pulse-app "$@" ;;
    web) web; python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public ;;
    check)
        blood check
        blood test
        native
        web
        xvfb-run -a -s "-screen 0 1024x768x24" sh -c 'PULSE_DISPLAY=$DISPLAY python3 check.py' ;;
    *) exit 2 ;;
esac
