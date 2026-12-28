#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p target
"$blood" build nav_demo --release --emit cdylib -o target/steering.so
mkdir "$work/demo"
cp -r packages/nav packages/bnav "$work/"
cp examples/nav/crossing.blood examples/nav/group.blood "$work/demo/"
cp examples/nav/package.web "$work/demo/package.blood"
root=$PWD
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["nav", "bnav", "demo"] }' > workspace.blood
"$blood" check
"$blood" build nav_demo --target wasm32-unknown-unknown --emit cdylib --release -o "$root/target/group.wasm"
