#!/usr/bin/env bash
# Explicit opt-in to the pinned CC0 fixture and the local browser comparison.
set -euo pipefail
cd "$(dirname "$0")/../.."
demo=examples/rig-view
out=target/rig-view
"$demo/build.sh"
python3 "$demo/knight.py"
export RIG_STUDIO=1 RIG_CPU=0 RIG_LOD=0 RIG_LOW=1
export RIG_ADD=0 RIG_CULL=0 RIG_OVERLAY=0 RIG_BGRA=0
(
  export RIG_ADD=1 RIG_CULL=1 RIG_OVERLAY=1 RIG_BGRA=1
  "$demo/native.sh"
  python3 "$demo/check_web.py" --studio --low --compare --variant
)
"$demo/native.sh"
python3 "$demo/check_web.py" --studio --low --compare
"$demo/native.sh" --coverage > "$out/cov.log"
RIG_CULL=1 "$demo/native.sh" --coverage > "$out/cull.log"
"$demo/native.sh" --timer > "$out/timer.log"
python3 "$demo/report.py" "$out/timer.log" "$out/cov.log" "$out/cull.log" > "$out/studio.json"
cat "$out/studio.json"
