#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ "$(uname -s)" = Darwin ]; then
    # Blood runs the compiler with a sanitized environment. Put the Homebrew SDL2 folders in a wrapper.
    sdl=${SDL_PREFIX:-$(brew --prefix sdl2)}
    printf '#!/bin/sh\nexec "%s" "-I%s/include" "-L%s/lib" -Qunused-arguments "$@"\n' \
        "$(command -v "${CC:-clang}")" "$sdl" "$sdl" >"$work/clang"
    chmod +x "$work/clang"
    export BLOOD_CC="$work/clang" CC="$work/clang"
fi
if [ "${1:-}" = "--installed" ]; then
    tools/cli/bloodsport kit "$work/kit.tar.gz" --with-hosts
    for action in install audit; do
        tools/cli/bloodsport kit "$work/kit.tar.gz" "--$action" "$work/sdk" \
            --package platform_native --package audio_sdl --package bloodsport.audio >"$work/$action.json"
    done
    mkdir "$work/demo"
    cp examples/audio-sdl/*.blood "$work/demo/"
    cd "$work"
    python3 - <<'PYTHON'
import json
from pathlib import Path
members = json.loads(Path("install.json").read_text()) + ["demo"]
Path("workspace.blood").write_text('Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }')
manifest = Path("demo/package.blood")
manifest.write_text(manifest.read_text().replace("deps: [", 'deps: [\n        Dep { name: "platform_native", allow_ffi: true }'))
Path("demo/clock.blood").write_text("""namespace queue_demo

test "installed native timer" {
    provide { platform_native.Host } {
        let window = platform_native.Host.open(64, 64)
        assert window != 0u32
        let before = platform_native.Host.now_ns()
        platform_native.Host.close(window)
        assert platform_native.Host.now_ns() >= before
    }
}
""")

PYTHON
else
    ${CC:-cc} -std=c11 -Wall -Wextra -Werror examples/audio-sdl/events.c -lSDL2 -o "$work/events"
    SDL_AUDIODRIVER=dummy "$work/events"
    cp -r backends/audio-sdl "$work/adapter"
    mkdir "$work/demo" "$work/spatial"
    cp -r vendor/blood/pkg/audio "$work/audio"
    cp packages/audio/*.blood "$work/spatial/"
    cp examples/audio-sdl/*.blood "$work/demo/"
    cd "$work"
    echo 'Workspace { toolchain: "0.0.25", members: ["adapter", "demo", "audio", "spatial"] }' > workspace.blood
fi
"$blood" check
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$blood" test
"$blood" build queue_demo.main --release -o demo-bin
SDL_AUDIODRIVER=disk SDL_DISKAUDIOFILE=capture.raw ./demo-bin
python3 - <<'PY'
import struct
with open("capture.raw", "rb") as stream:
    frames = list(struct.iter_unpack("=ff", stream.read()))
assert len(frames) >= 16384
peaks = [(i, pair) for i, pair in enumerate(frames) if max(map(abs, pair)) > 0.0001]
assert len(peaks) == 32
for index, (frame, pair) in enumerate(peaks):
    assert frame == peaks[0][0] + 512 * index
    assert abs(pair[index % 2]) < 0.0001
    assert abs(pair[1 - index % 2] - (0.1772 if index < 16 else 0.0886)) < 0.0001
print("SDL2 disk driver verified stereo float output")
PY
