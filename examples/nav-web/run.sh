#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
mkdir -p target
"$blood" build nav_web --target wasm32-unknown-unknown --release --emit cdylib -o target/nav.wasm
python3 examples/nav-web/browser.py
