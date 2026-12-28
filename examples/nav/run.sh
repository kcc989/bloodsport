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
mkdir "$work/demo"
cp -r packages/nav packages/bnav "$work/"
if [ "${1:-}" = --first ]; then
    cp examples/nav/first.blood.in "$work/demo/main.blood"
    sed '/ffi: Ffi/d' examples/nav/package.blood > "$work/demo/package.blood"
else
    cp examples/nav/*.blood "$work/demo/"
fi
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["nav", "bnav", "demo"] }' > workspace.blood
"$blood" check
"$blood" test nav_demo bloodsport.nav
"$blood" build nav_demo.main --release -o demo-bin
./demo-bin
