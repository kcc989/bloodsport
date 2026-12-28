#!/usr/bin/env bash
# Build a native Blood program with this package and bgpu.
# Usage: build.sh [--ir TARGET | --library] OUTPUT ENTRY PACKAGE_FOLDER...
# With --ir, OUTPUT is a folder of LLVM IR for another system, such as windows-x64.
# With --library, OUTPUT is a shared library with the exports of the package ENTRY.
# It keeps its build workspace at OUTPUT-stage, so that Blood compiles only what changed.
set -euo pipefail
emit=()
if [[ $1 == --ir ]]; then
  emit=(--target "$2" --emit ir)
  shift 2
elif [[ $1 == --library ]]; then
  emit=(--emit cdylib)
  shift
fi
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
blood=$(realpath "$(command -v "${BLOOD:-blood}")")
mkdir -p "$(dirname "$1")"
output=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")
entry=$2
shift 2
stage=$output-stage
rm -rf "$stage/packages" "$stage/bgpu"
mkdir -p "$stage/packages"
for package in "$here" "$@"; do
  # Two packages can have folders with the same name.
  folder=$stage/packages/$(basename "$package")
  while [[ -e $folder ]]; do folder+=-2; done
  cp -R "$package" "$folder"
done
cp -R "$wgpu/packages" "$stage/bgpu"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/*", "bgpu/*"] }' > "$stage/workspace.blood"
if [[ $(uname -s) == Darwin && -d $stage/packages/platform-native && -z ${BLOOD_CC:-} ]]; then
  # Blood runs the compiler without the environment. This wrapper gives it the folders of Homebrew's SDL2.
  sdl=${SDL_PREFIX:-$(brew --prefix sdl2)}
  printf '#!/bin/sh\nexec "%s" "-I%s/include" "-L%s/lib" -Qunused-arguments "$@"\n' \
    "$(command -v "${CC:-clang}")" "$sdl" "$sdl" > "$stage/clang"
  chmod +x "$stage/clang"
  export BLOOD_CC=$stage/clang
fi
cd "$stage"
"$blood" build "$entry" ${emit[@]+"${emit[@]}"} -o "$output" >&2
