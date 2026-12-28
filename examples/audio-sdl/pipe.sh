#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p target "$work/demo" "$work/spatial"
cp -r backends/audio-sdl "$work/adapter"
cp -r vendor/blood/pkg/audio "$work/audio"
cp packages/audio/*.blood "$work/spatial/"
cp examples/audio-sdl/pipe.blood examples/audio-sdl/package.blood "$work/demo/"
cat > "$work/demo/main.blood" <<'BLOOD'
namespace queue_demo
pub fn main() needs { std.sys.Clock, std.sys.Stdio } fails { std.sys.IoError } {
    provide { audio_sdl.Host } { play_pipe()? }
}
BLOOD
(
    cd "$work"
    echo 'Workspace { toolchain: "0.0.25", members: ["adapter", "demo", "audio", "spatial"] }' > workspace.blood
    "$blood" check
    "$blood" build queue_demo.main --release -o pipe-player
)
cp "$work/pipe-player" target/pipe-player
python3 examples/audio-sdl/pipe.py
