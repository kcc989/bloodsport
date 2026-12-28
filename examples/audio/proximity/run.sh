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
python3 scripts/sdk.py --with-hosts "$work/kit.tar.gz"
python3 scripts/sdk.py "$work/kit.tar.gz" --install "$work/sdk" --package bloodsport.nav --package bloodsport.audio
cd "$work"
test ! -e sdk/packages/physics && test ! -e sdk/packages/gfx || exit 1
echo 'Workspace {toolchain:"0.0.25",members:["app","sdk/vendor/blood/pkg/audio","sdk/packages/audio","sdk/packages/nav"]}' >workspace.blood
sh sdk/packages/nav/build.sh
"$blood" check
"$blood" build proximity --release --emit cdylib -o mix.so
cp package.web app/package.blood
cp sdk/packages/nav/package.web sdk/packages/nav/package.blood
"$blood" check
"$blood" build proximity --target wasm32-unknown-unknown --release --emit cdylib -o mix.wasm
python3 check.py
