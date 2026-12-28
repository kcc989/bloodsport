#!/usr/bin/env bash
# Build the browser game into target/topple/web.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
out=$PWD/target/topple/web
mkdir -p "$out"
source examples/topple/stage.sh
(cd "$stage" && blood check && blood build topple --release --target wasm32-unknown-unknown --emit cdylib -o "$out/topple.wasm")
cp examples/topple/{index.html,app.js} backends/gfx-web/lit.{js,wgsl} backends/platform-web/host.js \
    backends/audio-web/output.mjs vendor/bloodshot/THIRD-PARTY-NOTICES.md "$out/"
cp vendor/bloodshot/LICENSE "$out/LICENSE"
mkdir -p "$out/bbox3d"
cp packages/bbox3d/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/bbox3d/"
