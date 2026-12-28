#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
out=$PWD/target/yard
mkdir -p "$tmp/native" "$tmp/web" "$tmp/spatial" "$out"
cp -r vendor/blood/pkg/audio "$tmp/audio"
cp -r backends/audio-sdl "$tmp/sdl"
cp packages/audio/*.blood "$tmp/spatial/"
for mode in native web; do
    cp examples/yard/package."$mode" "$tmp/$mode/package.blood"
    cp examples/yard/yard.blood examples/yard/"$mode".blood "$tmp/$mode/"
done
cp examples/yard/index.html backends/audio-web/output.mjs backends/audio-web/queue-processor.mjs "$out/"
cd "$tmp"
echo 'Workspace { toolchain:"0.0.25", members:["audio","spatial","sdl","native"] }' > workspace.blood
"$blood" check
"$blood" build yard.main --release -o "$out/yard"
echo 'Workspace { toolchain:"0.0.25", members:["audio","spatial","web"] }' > workspace.blood
"$blood" check
"$blood" build yard --release --target wasm32-unknown-unknown --emit cdylib -o "$out/yard.wasm"
