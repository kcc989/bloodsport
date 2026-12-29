#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/app"
cp examples/audio/proximity/mix.blood.in "$work/app/mix.blood"
cp examples/audio/proximity/package.native "$work/app/package.blood"
cp examples/audio/proximity/package.web examples/audio/proximity/check.py "$work/"
tools/cli/bloodsport kit --with-hosts "$work/kit.tar.gz"
tools/cli/bloodsport kit "$work/kit.tar.gz" --install "$work/sdk" --package bloodsport.nav --package bloodsport.audio
cd "$work"
test ! -e sdk/packages/physics && test ! -e sdk/packages/gfx || exit 1
echo 'Workspace {toolchain:"0.0.25",members:["app","sdk/vendor/blood/pkg/audio","sdk/packages/audio","sdk/packages/nav","sdk/packages/bnav"]}' >workspace.blood
"$blood" check
"$blood" build proximity --release --emit cdylib -o mix.so
cp package.web app/package.blood
"$blood" check
"$blood" build proximity --target wasm32-unknown-unknown --release --emit cdylib -o mix.wasm
python3 check.py
