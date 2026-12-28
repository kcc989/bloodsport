#!/usr/bin/env bash
# Optional CC0 fixture, software parity test and synchronized pass timings.
set -euo pipefail
cd "$(dirname "$0")/../.."
demo=examples/rig-view
out=target/rig-view
"$demo/build.sh"
python3 "$demo/knight.py"
python3 "$demo/knight.py" --lod
export RIG_KNIGHT=1 RIG_LOW=1 RIG_CPU=0 RIG_LOD=0
for name in knight knight-low; do
  flags=()
  if [[ $name == knight-low ]]; then
    export RIG_LOD=1
    flags=(--lod)
  fi
  "$demo/native.sh"
  python3 "$demo/check_web.py" --knight --low --compare "${flags[@]}"
  "$demo/native.sh" --stages > "$out/$name-gpu-512/stages.log"
done
RIG_LOD=0 RIG_CPU=1 "$demo/native.sh"
python3 "$demo/check_web.py" --knight --low --compare --cpu
python3 "$demo/compare.py" --knight --low
python3 "$demo/quality.py" > "$out/character.json"
cat "$out/character.json"
