#!/usr/bin/env bash
# Verify SDL and headless consumers against separate installed source trees.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
export BLOOD=${BLOOD:-$(command -v blood)}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/hosts.tar.gz
tools/cli/bloodsport kit "$kit" --with-hosts
check_client() {
    local sample=$1
    shift
    local project=$stage/$sample
    mkdir -p "$project/examples"
    tools/cli/bloodsport kit "$kit" --install "$project/sdk" "$@"
    tools/cli/bloodsport kit "$kit" --audit "$project/sdk" "$@" >"$project/lock.json"
    cp -R "examples/$sample" "$project/examples/"
    (
        cd "$project"
        ln -s sdk/backends backends
        ln -s sdk/packages packages
        ln -s sdk/vendor vendor
        if [[ $sample == audio-sdl ]]; then
            test ! -e backends/platform-native
            examples/audio-sdl/run.sh
        else
            test ! -e backends/audio-sdl
            examples/platform-only/proof.sh test
            python3 - <<'WIRE' >input.bsir
import struct, sys
sys.stdout.buffer.write(struct.pack("<4sIII", b"BSIR", 65536, 2, 0)
                        + struct.pack("<QQIIii", 10, 0, 1, 1, 44, 0)
                        + struct.pack("<QQIIii", 20, 0, 1, 2, 44, 0))
WIRE
            examples/platform-only/proof.sh replay <input.bsir | grep -F 'Events 2 · Presses 1 · Releases 1 · End 20 ns'
            "${CC:-clang}" -std=c11 -Wall -Wextra -Werror examples/platform-only/tests/lifecycle.c -lSDL2 -o lifecycle
            SDL_VIDEODRIVER=dummy ./lifecycle
        fi
        (cd sdk && sha256sum --quiet -c SHA256SUMS)
    )
}
check_client audio-sdl --package bloodsport.audio --package audio_sdl
check_client platform-only --package headless --package platform_native --package platform_web
