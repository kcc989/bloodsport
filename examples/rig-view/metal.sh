#!/usr/bin/env bash
# Apple Silicon indexed scene. Supply a local SDL2.framework and the prefix from scripts/bgpu.sh.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk=$(cd "${RIG_SDK:-$root}" && pwd)
out=$root/target/rig-view-metal
platform=$sdk/backends/platform-native
wgpu=$(cd "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}" && pwd)
benchmark=false
if [[ ${1:-} == --benchmark || ${1:-} == --benchmark-build ]]; then
    benchmark=true
    export RIG_CPU=0 RIG_LOD=0
fi
if ! $benchmark; then
    frameworks=$(cd "${SDL_FRAMEWORKS:?Set SDL_FRAMEWORKS to the directory containing SDL2.framework}" && pwd)
    test -f "$frameworks/SDL2.framework/SDL2"
fi
test -f "$wgpu/lib/libwgpu_native.dylib"
cc=${CC:-clang}
args=(-target arm64-apple-macos15.0)
if [[ $(uname -s) != Darwin ]]; then
    if [[ ${1:-} != --build && ${1:-} != --benchmark-build ]]; then echo "Metal execution requires macOS" >&2; exit 2; fi
    # Cross-link only. No Apple frameworks or SDK are shipped with the SDK.
    libc=${ZIG_LIBC:?Set ZIG_LIBC to Zig 0.14.1 lib/libc for the cross-check}
    # Blood sanitizes its compiler environment. Provide the target linker
    # and libSystem stubs only for the macOS link, never the host tests.
    wrapper=$(mktemp -d)
    trap 'rm -rf "$wrapper"' EXIT
    printf '#!/bin/bash\ncase "$*" in\n  *apple*|*darwin*) exec %q -fuse-ld=lld -L%q "$@" ;;\n  *) exec %q "$@" ;;\nesac\n' \
        "$(command -v "$cc")" "$libc/darwin" "$(command -v "$cc")" > "$wrapper/clang"
    chmod +x "$wrapper/clang"
    export BLOOD_CC="$wrapper/clang"
    args+=(--no-default-config -isystem "$libc/include/any-macos-any" -L"$libc/darwin" -fuse-ld=lld)
else
    args+=(-isysroot "$(xcrun --sdk macosx --show-sdk-path)")
fi
unset BS_ALLOW_NONCOMPLIANT
examples/rig-view/build.sh --metal
if [[ ${RIG_STUDIO:-0} == 1 || ${RIG_KNIGHT:-0} == 1 ]]; then
    python3 examples/rig-view/knight.py
    cp target/rig-view/web/knight.{glb,rgba} "$out/web/"
fi
if $benchmark; then
    cd "$out"
    "$cc" "${args[@]}" -O2 -std=c23 -Wall --embed-dir="$sdk/backends/gfx-web" \
        -I. -I"$sdk/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$sdk/backends/gfx-wgpu" \
        "$root/examples/rig-view/native.c" -L. -lrig -L"$wgpu/lib" -lwgpu_native \
        -Wl,-rpath,@executable_path -Wl,-rpath,"$wgpu/lib" -o profile
    file profile librig.dylib
    if [[ ${1:-} == --benchmark-build ]]; then exit 0; fi
    ./profile --timer | tee timer.log
    python3 "$root/examples/rig-view/report.py" timer.log
    exit 0
fi
cd "$out"
"$cc" "${args[@]}" -O2 -std=c23 -Wall --embed-dir="$sdk/backends/gfx-web" \
    -I. -I"$platform" -I"$sdk/vendor/bloodshot/src/linux" -I"$wgpu/include" \
    -I"$sdk/backends/gfx-wgpu" -F"$frameworks" -framework SDL2 \
    "$root/examples/rig-view/window.c" "$platform/window.c" -L. -lrig -L"$wgpu/lib" -lwgpu_native \
    -Wl,-rpath,@executable_path -Wl,-rpath,"$frameworks" -Wl,-rpath,"$wgpu/lib" -o window
file window librig.dylib
if [[ ${1:-} == --build ]]; then exit 0; fi
export SDL_VIDEODRIVER=cocoa
exec ./window
