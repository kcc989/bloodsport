#!/usr/bin/env bash
# Portable SDL development check. No project-wide dependency installation.
set -euo pipefail
if [[ $# -gt 1 || ( $# == 1 && $1 != --window ) ]]; then
    echo "Usage: $0 [--window]" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cc=${CC:-clang}
if [[ $(uname -s) == Darwin && -z ${SDL_PREFIX:-} ]]; then
    SDL_PREFIX=$(brew --prefix sdl2)
fi
if [[ -n ${SDL_PREFIX:-} ]]; then
    # Blood runs the compiler with a sanitized environment. Keep SDL flags local.
    printf '#!/bin/bash\nexec %q -I%q -L%q -Qunused-arguments "$@"\n' \
        "$(command -v "$cc")" "$SDL_PREFIX/include" "$SDL_PREFIX/lib" > "$work/clang"
    chmod +x "$work/clang"
    export BLOOD_CC="$work/clang"
    cc=$BLOOD_CC
fi
host=backends/platform-native
python3 examples/platform-only/tests/verify_files.py
tests=examples/platform-only/tests
"$cc" -std=c11 -Wall -Wextra -Werror -I"$host" "$tests/windows_path.c" -o "$work/windows_path"
"$work/windows_path"
"$cc" -std=c11 -pthread -Wall -Wextra -Werror -I"$host" "$tests/files.c" "$host/files.c" -o "$work/files"
(cd "$work" && ulimit -n 128 && ./files)
"$cc" -std=c11 -Wall -Wextra -Werror -I"$host" "$tests/windows.c" "$host/window.c" -lSDL2 -o "$work/windows"
"$cc" -std=c11 -Wall -Wextra -Werror "$tests/controller.c" -lSDL2 -o "$work/controller"
"$cc" -std=c11 -Wall -Wextra -Werror "$tests/text.c" -lSDL2 -o "$work/text"
"$cc" -std=c11 -Wall -Wextra -Werror "$tests/lifecycle.c" -lSDL2 -o "$work/lifecycle"
if [[ $(uname -s) == Linux ]]; then
    "$cc" -std=c11 -pthread -Wall -Wextra -Werror -I"$host" "$tests/export.c" "$host/files.c" -o "$work/export"
    mkdir "$work/output"
    (cd "$work/output" && ../export)
fi
SDL_VIDEODRIVER=dummy "$work/lifecycle"
SDL_VIDEODRIVER=dummy "$work/text"
SDL_VIDEODRIVER=dummy "$work/windows"
SDL_VIDEODRIVER=dummy "$work/controller"
examples/platform-only/proof.sh test
if [[ ${1:-} == --window ]]; then
    examples/platform-only/proof.sh native
fi
