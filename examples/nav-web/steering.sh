#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
examples/nav-web/build-crowd.sh
python3 -B examples/nav-web/steering.py
