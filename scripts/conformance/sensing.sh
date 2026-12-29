#!/usr/bin/env bash
# Reuse the scanner's own native and Chromium proof in a selected installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${1:?Supply a fresh external directory}"
mkdir "$1"
out=$(cd "$1" && pwd)
export PATH="$PWD/.tools/blood:$PATH"
tools/cli/bloodsport kit "$out/kit.tar.gz" --with-hosts --with-extras
tools/cli/bloodsport kit "$out/kit.tar.gz" --install "$out/project" --package sensing
tools/cli/bloodsport kit "$out/kit.tar.gz" --audit "$out/project" --package sensing
test ! -e "$out/project/extras/world"
test ! -e "$out/project/packages/physics/character"
mkdir -p "$out/project/examples/physics"
cp -R examples/physics/sensing "$out/project/examples/physics/"
"$out/project/examples/physics/sensing/verify.sh" --web
