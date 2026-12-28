#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
case "${1:-}" in
    ""|--first) ;;
    *) echo "usage: $0 [--first]" >&2; exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
source_root=${BLOOD_SOURCE:-$root/vendor/blood}
mkdir -p "$work/pkg/audio" "$work/adapter" "$work/demo" target
for file in buffer.blood fast_math.blood resample.blood; do
    cp "$source_root/pkg/audio/core/$file" "$work/pkg/audio/"
done
(cd "$work/pkg/audio" && shasum -a 256 -c "$root/packages/audio/core.sha256")
echo 'Package { name: "audio", caps: [.Fs] }' > "$work/pkg/audio/package.blood"
packages/audio/extract.sh > "$work/region.blood"
cmp "$work/region.blood" packages/audio/region.blood
cp packages/audio/*.blood "$work/adapter/"
if [ "${1:-}" = --first ]; then
    cp examples/audio/first.blood.in "$work/demo/main.blood"
    sed '/ffi: Ffi/d' examples/audio/package.blood > "$work/demo/package.blood"
else
    cp examples/audio/*.blood "$work/demo/"
fi
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["pkg/audio", "adapter", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build audio_demo.main --release -o demo-bin
./demo-bin
if [ "${1:-}" = --first ]; then exit 0; fi
python3 "$root/examples/audio/check.py" output.wav
cp output.wav "$root/target/audio.wav"
cp spatial.wav "$root/target/spatial.wav"
