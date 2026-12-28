#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
blood=${BLOOD:-.tools/blood/blood}
scripts/vendor.sh
mkdir -p target
"$blood" check
"$blood" test
"$blood" build hello.main -o target/hello
target/hello
"$blood" build hello.main --emit staticlib -o target/libphase.a
clang examples/hello/check.c target/libphase.a -lm -lpthread -o target/check
target/check
"$blood" build hello.main --target wasm32-unknown-unknown --emit cdylib -o target/phase.wasm
node examples/hello/check.mjs target/phase.wasm
