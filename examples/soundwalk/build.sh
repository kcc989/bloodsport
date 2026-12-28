#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
packages/nav/build.sh
mkdir -p target "$stage/demo" "$stage/nav" "$stage/spatial"
cp -r vendor/blood/pkg/audio "$stage/audio"
cp packages/audio/*.blood "$stage/spatial"
cp packages/nav/*.blood "$stage/nav"
cp -r packages/nav/lib "$stage/nav"
cp examples/soundwalk/package.native "$stage/demo/package.blood"
cp examples/soundwalk/walk.blood examples/soundwalk/mix.blood "$stage/demo"
(
    cd "$stage"
    echo 'Workspace { toolchain: "0.0.25", members: ["audio","spatial","nav","demo"] }' > workspace.blood
    "$blood" check
    "$blood" build soundwalk --release --emit cdylib -o walk.so
)
cp "$stage/walk.so" target/soundwalk.so
mkdir "$stage/browser"
cp examples/soundwalk/package.web "$stage/browser/package.blood"
cp examples/soundwalk/mix.blood examples/soundwalk/web.blood "$stage/browser"
(
    cd "$stage"
    echo 'Workspace { toolchain: "0.0.25", members: ["audio","spatial","browser"] }' > workspace.blood
    "$blood" check
    "$blood" build soundwalk --target wasm32-unknown-unknown --release --emit cdylib -o walk.wasm
)
cp "$stage/walk.wasm" target/soundwalk.wasm
