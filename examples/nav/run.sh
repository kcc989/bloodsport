#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
case "${1:-}" in
    ""|--first) ;;
    *) echo "usage: $0 [--first]" >&2; exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
blood=${BLOOD:-$PWD/.tools/blood/blood}
if [ -z "${BLOOD:-}" ] && [ ! -x "$blood" ]; then blood=blood; fi
packages/nav/build.sh
mkdir "$work/nav" "$work/demo"
cp packages/nav/*.blood "$work/nav/"
cp -r packages/nav/lib "$work/nav/"
if [ "${1:-}" = --first ]; then
    cp examples/nav/first.blood.in "$work/demo/main.blood"
    sed '/ffi: Ffi/d' examples/nav/package.blood > "$work/demo/package.blood"
else
    cp examples/nav/*.blood "$work/demo/"
fi
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["nav", "demo"] }' > workspace.blood
"$blood" check
"$blood" test
"$blood" build nav_demo.main --release -o demo-bin
./demo-bin
