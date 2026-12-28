#!/usr/bin/env bash
# Cross-compile only. No Apple SDK, SDL or device required.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
unset C_INCLUDE_PATH LIBRARY_PATH CPATH
for mode in default replace; do
    flags=()
    if [[ $mode == replace ]]; then flags+=(-DBS_EXPERIMENTAL_APPLE_REPLACE); fi
    "${ZIG:-zig}" cc -target aarch64-macos -std=c23 -Wall -Werror -O2 -g0 "${flags[@]}" \
        -c backends/platform-native/files.c -o "$work/$mode.o"
    file "$work/$mode.o" | grep 'Mach-O 64-bit arm64'
    # The unsupported stub exports the same ABI. Verify real OS references.
    strings "$work/$mode.o" > "$work/$mode.symbols"
    for symbol in _lseek _openat _pthread_create; do
        grep -Fx "$symbol" "$work/$mode.symbols"
    done
done
