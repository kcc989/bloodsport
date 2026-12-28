#!/usr/bin/env bash
# Exercise the existing Signal Field host in a disposable gfx-only installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
: "${WGPU_HOME:?Set WGPU_HOME to wgpu-native 29.0.1.1}"
export WGPU_HOME=$(realpath "$WGPU_HOME")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/hosts.tar.gz
timeout 60s python3 scripts/sdk.py "$kit" --with-hosts
timeout 60s python3 scripts/sdk.py "$kit" --install "$stage/sdk" --package gfx
timeout 60s python3 scripts/sdk.py "$kit" --audit "$stage/sdk" --package gfx > "$stage/lock.json"
python3 - "$stage/lock.json" <<'PY'
import json, sys
from pathlib import Path
lock = json.loads(Path(sys.argv[1]).read_text())
if set(lock["packages"]) != {"gfx"} or set(lock["hosts"]) != {"gfx"}:
    raise SystemExit("unexpected graphics dependency")
PY
# The field scripts locate the SDK relative to their own example directory.
mkdir -p "$stage/sdk/examples/draw"
cp -R examples/draw/field "$stage/sdk/examples/draw/"
cd "$stage/sdk"
timeout 120s examples/draw/field/build.sh
timeout 60s examples/draw/field/native.sh
timeout 90s python3 examples/draw/field/check.py
