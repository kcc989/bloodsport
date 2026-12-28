#!/usr/bin/env bash
# Test the game rules.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
source examples/topple/stage.sh
grep -v ld_flags examples/topple/package.web > "$stage/app/package.blood"
cd "$stage" && blood test app "$@"
