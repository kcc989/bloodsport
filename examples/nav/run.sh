#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
packages/nav/build.sh
mkdir "$work/nav" "$work/demo"
cp packages/nav/*.blood "$work/nav/"
cp -r packages/nav/lib "$work/nav/"
cp examples/nav/*.blood "$work/demo/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["nav", "demo"] }' > workspace.blood
blood check
blood test
blood build nav_demo.main --release -o demo-bin
./demo-bin
