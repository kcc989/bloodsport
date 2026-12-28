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
cp examples/soundwalk/walk.blood "$stage/demo"
(
    cd "$stage"
    echo 'Workspace { toolchain: "0.0.25", members: ["audio","spatial","nav","demo"] }' > workspace.blood
    "$blood" check
    "$blood" build soundwalk --release --emit cdylib -o walk.so
)
cp "$stage/walk.so" target/soundwalk.so
