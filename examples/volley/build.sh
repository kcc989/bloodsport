#!/usr/bin/env bash
# Build the browser game into target/volley/web, or with --native the window program target/volley/volley.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
game=examples/volley
gfx=packages/gfx
out=$root/target/volley/web
mkdir -p "$out/bbox3d"
cp $game/shaders/*.wgsl "$out/"
for stage in extract reduce expand; do cat $gfx/bloom.wgsl $gfx/bloom_$stage.wgsl > "$out/bloom_$stage.wgsl"; done
cat $gfx/shadow.wgsl $gfx/bloom.wgsl $gfx/bloom_grade.wgsl > "$out/bloom_grade.wgsl"
# The game and its web and native parts are three packages. Keep them apart in the build workspace.
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/volley"
cp $game/*.blood "$stage/volley/"
if [[ ${1:-} == --native ]]; then
    : "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
    cp -R $game/native "$stage/volley-native"
    bash backends/gfx-native/build.sh "$root/target/volley/volley" volley_native.main \
        packages/{physics,bbox3d,gfx,input,platform,audio} vendor/blood/pkg/audio \
        backends/{platform-native,audio-sdl,gfx-window} "$stage/volley" "$stage/volley-native"
    exit 0
fi
cp -R $game/web "$stage/volley-web"
for package in physics bbox3d gfx input; do cp -R "packages/$package" "$stage/$package"; done
echo 'Workspace { toolchain: "0.0.25", members: ["volley", "volley-web", "physics", "bbox3d", "gfx", "input"] }' > "$stage/workspace.blood"
(cd "$stage" && blood build volley_web --release --target wasm32-unknown-unknown --emit cdylib -o "$out/volley.wasm")
cp $game/web/{index.html,app.js} backends/platform-web/host.js backends/gfx-web/{commands,readback}.js \
    backends/audio-web/output.mjs vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/"
cp packages/bbox3d/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/bbox3d/"
