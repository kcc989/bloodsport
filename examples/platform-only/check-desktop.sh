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
gpu=$(cd "${WGPU_HOME:?Set WGPU_HOME to the wgpu-native 29 prefix}" && pwd)
test -f "$gpu/include/webgpu/wgpu.h"
host=backends/platform-native
tests=examples/platform-only/tests
flags=(-std=c2x -Wall -Werror -I"$host")
libs=(-L"$gpu/lib" -lwgpu_native -Wl,-rpath,"$gpu/lib")
mode=${1:---interactive}
case "$mode" in
    --interactive|--cross-apple|--xvfb) ;;
    *) echo 'Use --interactive, --xvfb or --cross-apple' >&2; exit 2 ;;
esac
if [[ $mode == --cross-apple || $(uname -s) == Darwin ]]; then
    test "$mode" != --xvfb
    frameworks=$(cd "${SDL_FRAMEWORKS:?Set SDL_FRAMEWORKS to the directory containing SDL2.framework}" && pwd)
    test -f "$frameworks/SDL2.framework/SDL2"
    test -f "$gpu/lib/libwgpu_native.dylib"
    flags+=(-target arm64-apple-macos15.0)
    if [[ $mode == --cross-apple ]]; then
        unset C_INCLUDE_PATH CPATH LIBRARY_PATH
        libc=${ZIG_LIB_DIR:?Set ZIG_LIB_DIR to Zig 0.14.1 lib}/libc
        flags+=(--no-default-config -isystem "$libc/include/any-macos-any" -L"$libc/darwin" -fuse-ld=lld)
    else
        test "$(uname -m)" = arm64
        flags+=(-isysroot "$(xcrun --sdk macosx --show-sdk-path)")
    fi
    libs+=(-F"$frameworks" -framework SDL2 -Wl,-rpath,"$frameworks")
    export SDL_VIDEODRIVER=cocoa
else
    test "$(uname -s)" = Linux
    test -f "$gpu/lib/libwgpu_native.so"
    libs+=(-lSDL2)
fi
stage='rooted file build'
"$cc" "${flags[@]}" -pthread "$tests/files.c" "$host/files.c" -o "$work/files"
stage='surface build'
"$cc" "${flags[@]}" -Ibackends/gfx-wgpu -Ivendor/bloodshot/src/linux -I"$gpu/include" \
    "$tests/present.c" "$host/window.c" "${libs[@]}" -o "$work/present"
if [[ $mode == --cross-apple ]]; then
    for bin in files present; do file "$work/$bin" | grep 'Mach-O 64-bit arm64 executable'; done
    strings "$work/present" > "$work/imports"
    for symbol in _SDL_Metal_CreateView _SDL_GetWindowSizeInPixels _wgpuInstanceCreateSurface _wgpuSurfacePresent; do
        grep -Fx "$symbol" "$work/imports"
    done
    echo 'Apple arm64 cross-link only. No probes executed.'
    exit 0
fi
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
        'PLATFORM_XVFB=$DISPLAY SDL_VIDEODRIVER=x11 python3 "$1" --present "$2"' sh "$tests/text_x11.py" "$work/present"
else
    "$work/present" --interactive
fi
echo 'Desktop file, input and surface checks passed'
