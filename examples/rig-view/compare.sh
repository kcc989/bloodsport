#!/usr/bin/env bash
# Full-density parity and timing, followed by the optional reduced topology.
set -euo pipefail
cd "$(dirname "$0")/../.."
demo=examples/rig-view
out=target/rig-view
"$demo/build.sh"
export RIG_SHELL=1 RIG_LOW=1
for mode in shell-cpu shell-gpu preview-gpu; do
  export RIG_CPU=0 RIG_LOD=0
  case "$mode" in
    shell-cpu) export RIG_CPU=1; flags=(--shell --cpu) ;;
    shell-gpu) flags=(--shell) ;;
    preview-gpu) export RIG_LOD=1; flags=(--preview) ;;
  esac
  "$demo/native.sh"
  "$demo/native.sh" --bench > "$out/$mode-512/native.log"
  python3 "$demo/check_web.py" --compare --low --bench "${flags[@]}"
done
python3 "$demo/compare.py" --shell --low
python3 "$demo/timings.py" shell-cpu-512 shell-gpu-512 preview-gpu-512 > "$out/timings.json"
cat "$out/timings.json"
