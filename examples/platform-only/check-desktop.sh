#!/usr/bin/env bash
# Local CLI smoke for a logged-in desktop. No downloads or package changes.
set -euo pipefail
unset PYTHONOPTIMIZE
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
stage=inputs
trap 'echo "Desktop smoke failed during $stage (line $LINENO)" >&2' ERR
cc=${CC:-clang}
host=backends/platform-native
tests=examples/platform-only/tests
flags=(-std=c2x -Wall -Werror -I"$host")
mode=${1:---interactive}
case "$mode" in
    --interactive|--cross-apple|--xvfb) ;;
    *) echo 'Use --interactive, --xvfb or --cross-apple' >&2; exit 2 ;;
esac
if [[ $mode == --cross-apple ]]; then
    unset C_INCLUDE_PATH CPATH LIBRARY_PATH
    libc=${ZIG_LIB_DIR:?Set ZIG_LIB_DIR to Zig 0.14.1 lib}/libc
    flags+=(-target arm64-apple-macos15.0 --no-default-config -isystem "$libc/include/any-macos-any" -L"$libc/darwin" -fuse-ld=lld)
elif [[ $(uname -s) == Darwin ]]; then
    test "$mode" != --xvfb
    test "$(uname -m)" = arm64
    export SDL_VIDEODRIVER=cocoa
else
    test "$(uname -s)" = Linux
fi
stage='rooted file build'
"$cc" "${flags[@]}" -pthread "$tests/files.c" "$host/files.c" -o "$work/files"
if [[ $mode == --cross-apple ]]; then
    file "$work/files" | grep 'Mach-O 64-bit arm64 executable'
    echo 'Apple arm64 cross-link of the file probe only. It did not run.'
    exit 0
fi
stage='surface build'
if [[ -z ${BLOOD:-} && -x .tools/blood/blood ]]; then export BLOOD=$PWD/.tools/blood/blood; fi
bash backends/gfx-native/build.sh "$work/present" present.main packages/{gfx,input,platform} \
    backends/{platform-native,gfx-window} examples/platform-only/present
stage='rooted file containment and restart'
(cd "$work" && ./files)
stage='input, resize and presentation'
unset BS_ALLOW_NONCOMPLIANT
if [[ $mode == --xvfb ]]; then
    status=0
    SDL_VIDEODRIVER=missing-driver "$work/present" --interactive 2>"$work/failure" || status=$?
    test "$status" = 3
    grep -q 'SDL window creation failed' "$work/failure"
    echo 'Missing driver rejected'
    SDL_VIDEODRIVER=x11 xvfb-run -a -n "$((300 + $$ % 10000))" -s "-screen 0 1024x768x24 -noreset" sh -c \
        'PLATFORM_XVFB=$DISPLAY python3 "$1" --present "$2"' sh "$tests/text_x11.py" "$work/present"
else
    "$work/present" --interactive
fi
echo 'Desktop file, input and surface checks passed'
