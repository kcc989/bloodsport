#!/usr/bin/env bash
# Run from the installed project. Only build products go in the temporary tree.
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -ne 0 && ( $# -ne 1 || ( $1 != --serve && $1 != --native ) ) ]]; then
    echo 'Usage: ./build.sh [--serve | --native]' >&2
    exit 2
fi
blood=$(command -v "${BLOOD:-blood}")
blood=$(realpath "$blood")
sha256sum -c samples.sha256
(cd sdk && sha256sum --quiet -c SHA256SUMS)
project=$PWD
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R app sdk workspace.blood *.glb "$stage/"
cd "$stage"
mkdir web
cp sdk/backends/gfx-web/mesh.{js,wgsl} "$project"/{index.html,gallery.js} web/
"$blood" check
"$blood" test
"$blood" build gallery --emit cdylib -o gallery.so
sed -i 's/Ffi {symbols/Ffi {common: Link {ld_flags:["--export-memory"]},symbols/' app/package.blood
"$blood" build gallery --target wasm32-unknown-unknown --emit cdylib -o web/gallery.wasm
if [[ ${1:-} == --native ]]; then
    : "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh in the SDK checkout}"
    export BLOOD=$blood
    bash "$project/gpu/build.sh" "$PWD/gpu.so" sdk/packages/gfx sdk/backends/gfx-native
    export PYTHONPATH="$project/gpu${PYTHONPATH:+:$PYTHONPATH}"
fi
python3 "$project/run.py" "$project/gallery.png" "$@"
