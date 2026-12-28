#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
mkdir -p target
sh packages/nav/build.sh
"$blood" build nav_demo --release --emit cdylib -o target/nav-recipes.so
BS_NAV_RECIPE_LIB="$PWD/target/nav-recipes.so" sh examples/nav-web/run.sh
