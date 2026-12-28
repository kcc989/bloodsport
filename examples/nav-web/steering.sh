#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
packages/nav/build.sh
backends/nav-web/build-steering.sh
"$blood" build nav_demo --release --emit cdylib -o target/steering.so
mkdir "$work/nav" "$work/demo"
cp packages/nav/nav.blood packages/nav/avoidance.blood "$work/nav/"
cp packages/nav/package.web "$work/nav/package.blood"
cp examples/nav/crossing.blood examples/nav/group.blood "$work/demo/"
cp examples/nav/package.web "$work/demo/package.blood"
root=$PWD
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["nav", "demo"] }' > workspace.blood
"$blood" check
"$blood" build nav_demo --target wasm32-unknown-unknown --emit cdylib --release -o "$root/target/group.wasm"
python3 -B "$root/examples/nav-web/steering.py"
