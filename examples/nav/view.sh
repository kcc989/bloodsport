#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
mkdir -p target
packages/nav/build.sh
"$blood" build nav_demo --release --emit cdylib -o target/inspect.so
cd target
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra ../examples/nav/view.cpp -L. -l:inspect.so -lSDL2 -Wl,-rpath,'$ORIGIN' -o nav-view
exec ./nav-view "$@"
