#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
${CC:-cc} -std=c11 -Wall -Wextra -Werror examples/audio-sdl/events.c -lSDL2 -o "$work/events"
SDL_AUDIODRIVER=dummy "$work/events"
cp -r backends/audio-sdl "$work/adapter"
mkdir "$work/demo" "$work/spatial"
cp -r vendor/blood/pkg/audio "$work/audio"
cp packages/audio/*.blood "$work/spatial/"
cp examples/audio-sdl/*.blood "$work/demo/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["adapter", "demo", "audio", "spatial"] }' > workspace.blood
"$blood" check
SDL_AUDIODRIVER=dummy "$blood" test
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
