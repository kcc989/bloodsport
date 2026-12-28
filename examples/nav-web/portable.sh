#!/bin/sh
# Compare the browser build with the native build on the same recipes.
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
mkdir -p target
"$blood" build nav_demo --release --emit cdylib -o target/nav-recipes.so
BS_NAV_RECIPE_LIB="$PWD/target/nav-recipes.so" sh examples/nav-web/run.sh
