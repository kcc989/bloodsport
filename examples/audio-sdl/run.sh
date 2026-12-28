#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -r backends/audio-sdl "$work/adapter"
mkdir "$work/demo"
cp examples/audio-sdl/*.blood "$work/demo/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["adapter", "demo"] }' > workspace.blood
"$blood" check
SDL_AUDIODRIVER=dummy "$blood" test
"$blood" build queue_demo.main --release -o demo-bin
SDL_AUDIODRIVER=disk SDL_DISKAUDIOFILE=capture.raw ./demo-bin
python3 - <<'PY'
import struct
with open("capture.raw", "rb") as stream:
    frames = list(struct.iter_unpack("=ff", stream.read()))
assert len(frames) >= 2048
assert [pair for pair in frames if pair != (0, 0)] == [(0.25, -0.5)]
print("SDL2 disk driver verified stereo float output")
PY
