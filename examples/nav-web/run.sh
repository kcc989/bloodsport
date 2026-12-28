#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp backends/nav-web/prepare-generator.py backends/nav-web/recipe.mjs "$work/"
cp backends/nav-web/*.blood backends/nav-web/*.json backends/nav-web/host.mjs "$work/"
cp examples/nav-web/proof.mjs examples/nav-web/browser.py "$work/"
cd "$work"
"$blood" check
"$blood" build nav_web --target wasm32-unknown-unknown --emit cdylib -o nav.wasm
npm ci --ignore-scripts --no-audit --no-fund
python3 prepare-generator.py
python3 browser.py
