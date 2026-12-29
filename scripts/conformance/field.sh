#!/usr/bin/env bash
# Exercise the existing Signal Field host in a disposable gfx-only installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
export WGPU_HOME=$(realpath "$WGPU_HOME")
root=$PWD
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/hosts.tar.gz
selection=(--package gfx --gfx-adapter commands --gfx-adapter native --gfx-adapter shaders)
timeout 60s tools/cli/bloodsport kit "$kit" --with-hosts
timeout 60s tools/cli/bloodsport kit "$kit" --install "$stage/sdk" "${selection[@]}"
timeout 60s tools/cli/bloodsport kit "$kit" --audit "$stage/sdk" "${selection[@]}" > "$stage/lock.json"
python3 - "$stage/lock.json" <<'PY'
import json, sys
from pathlib import Path
lock = json.loads(Path(sys.argv[1]).read_text())
if set(lock["packages"]) != {"gfx"} or set(lock["hosts"]) != {"gfx"}:
    raise SystemExit("unexpected graphics dependency")
if lock["gfx_adapters"] != ["commands","native","shaders"] or "backends/gfx-web/lit.js" in lock["hosts"]["gfx"]:
    raise SystemExit("unexpected graphics adapters")
PY
# The field scripts locate the SDK relative to their own example directory.
mkdir -p "$stage/project/examples/draw"
cp -R examples/draw/field "$stage/project/examples/draw/"
for directory in packages backends vendor; do
    ln -s "../sdk/$directory" "$stage/project/$directory"
done
cd "$stage/project"
timeout 120s examples/draw/field/build.sh
# This also compiles bgpu into the native program.
timeout 300s examples/draw/field/native.sh
# Flight adds 42 cross-host frames plus paired motion and history checks.
timeout 300s python3 examples/draw/field/check.py
timeout 60s "$root/tools/cli/bloodsport" kit "$kit" --audit "$stage/sdk" "${selection[@]}" > "$stage/after.json"
cmp "$stage/lock.json" "$stage/after.json"
