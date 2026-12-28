#!/usr/bin/env bash
# Usage: build.sh OUTPUT.so GFX_PACKAGE GFX_NATIVE_PACKAGE
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
bash "$3/build.sh" --library "$1" asset_gpu "$2" "$here"
