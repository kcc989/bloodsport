#!/usr/bin/env bash
# Optional CC0 test. The source and raw atlas are only needed for reference captures.
set -euo pipefail
cd "$(dirname "$0")/../.."
demo=examples/rig-view
out=target/rig-view
"$demo/build.sh"
python3 "$demo/knight.py" --texture-source
stage=$(mktemp -d "$out"/cook.XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
python3 examples/assets/cook.py "$out/web/knight.glb" "$stage/skin" --node 50 --clip 0
python3 packages/assets/cook_texture.py "$out/atlas.png" "$stage/color"
mkdir -p "$out/web/cooked"
cp "$stage/skin"/{manifest.json,mesh.bmas,clip.bmas} "$stage/color/texture.bmas" "$out/web/cooked/"
python3 - "$stage" "$out/web/cooked" <<'PYTHON'
import json,sys
from pathlib import Path
stage,out=map(Path,sys.argv[1:])
mesh=json.loads((stage/"skin/manifest.json").read_bytes())
atlas=json.loads((stage/"color/manifest.json").read_bytes())
(out/"material.json").write_text(json.dumps(dict(schema=1,filter="linear",
    mesh_sha256=mesh["mesh_sha256"],texture_sha256=atlas["artifact_sha256"])))
PYTHON
if [[ ${1:-} == --build-only ]]; then exit 0; fi
export RIG_ADD=0 RIG_CULL=0 RIG_OVERLAY=0 RIG_BGRA=0
export RIG_CPU=0 RIG_LOW=1 RIG_STUDIO=1 RIG_LOD=0
RIG_COOKED=0 "$demo/native.sh"
RIG_COOKED=1 "$demo/native.sh"
for file in "$out"/studio-gpu-512/rig-{1,10,50}-{0,1,2,3}.rgba; do
  cmp "$file" "$out/cooked-gpu-512/${file##*/}"
done
python3 "$demo/check_web.py" --cooked --low --compare
