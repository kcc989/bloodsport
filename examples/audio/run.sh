#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
rev=427981f4d5a53da52eaa1f70b75170bd23c2de46
mkdir -p "$work/pkg/audio" "$work/adapter" "$work/demo" target
for file in buffer.blood fast_math.blood resample.blood; do
    if [ -n "${BLOOD_SOURCE:-}" ]; then
        cp "$BLOOD_SOURCE/pkg/audio/core/$file" "$work/pkg/audio/"
    else
        curl --retry 2 -fsSL "https://raw.githubusercontent.com/anomalyco/blood/$rev/pkg/audio/core/$file" -o "$work/pkg/audio/$file"
    fi
done
(cd "$work/pkg/audio" && shasum -a 256 -c "$root/packages/audio/core.sha256")
echo 'Package { name: "audio", caps: [.Fs] }' > "$work/pkg/audio/package.blood"
packages/audio/extract.sh > "$work/region.blood"
cmp "$work/region.blood" packages/audio/region.blood
cp packages/audio/*.blood "$work/adapter/"
cp examples/audio/*.blood "$work/demo/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["pkg/audio", "adapter", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build audio_demo.main --release -o demo-bin
./demo-bin
python3 "$root/examples/audio/check.py" output.wav
cp output.wav "$root/target/audio.wav"
cp spatial.wav "$root/target/spatial.wav"
