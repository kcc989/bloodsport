#!/usr/bin/env bash
set -euo pipefail
unset PYTHONOPTIMIZE
cd "$(dirname "$0")"
build_cli() { blood build pulse_cli.main -o pulse-replay >&2; }
native() { blood build pulse_native.main -o pulse-app >&2; }
web() { blood build pulse_bridge --emit cdylib --target wasm32-unknown-unknown -o public/pulse.wasm; }
if [[ ! -d native && ${1:-check} != check && ${1:-check} != headless ]]; then
    echo 'This workspace only includes the headless host. Choose check or headless.' >&2
    exit 2
fi
case "${1:-check}" in
    headless)
        [[ $# == 3 ]] || { echo 'Usage: ./run.sh headless K4 exact|10ms|skip|defer < input.bsic' >&2; exit 2; }
        build_cli
        ./pulse-replay "$2" "$3" ;;
    live)
        (( $# <= 2 )) || { echo 'Usage: ./run.sh live [relative-config]' >&2; exit 2; }
        native
        ./pulse-app live "${2-pulse.cfg}" ;;
    record|replay|timing) native; ./pulse-app "$@" ;;
    web) web; python3 -m http.server "${PORT:-8080}" --bind 127.0.0.1 --directory public ;;
    check)
        blood check
        blood test
        build_cli
        python3 cli/check.py
        python3 cli/timing_test.py
        if [[ ! -d native ]]; then exit 0; fi
        native
        web
        xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c 'PULSE_DISPLAY=$DISPLAY SDL_VIDEODRIVER=x11 python3 check.py' ;;
    *) echo 'Choose live, record, replay, timing, web, headless or check.' >&2; exit 2 ;;
esac
