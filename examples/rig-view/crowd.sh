#!/usr/bin/env bash
# Installed kit, headless. No SDL window, Playwright or browser required.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${RIG_SDK:?Set RIG_SDK to the installed kit with animation, assets and gfx lit hosts}"
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
case "${1:-}" in
    --allow-software|--require-hardware) ;;
    *) echo "Usage: $0 --require-hardware|--allow-software" >&2; exit 2 ;;
esac
if [[ $1 == --require-hardware ]]; then unset BS_ALLOW_NONCOMPLIANT; fi
unset RIG_PAINT RIG_FRAMES RIG_STUDIO RIG_COOKED RIG_LOD
export RIG_MORPH=1 RIG_CPU=0
demo=examples/rig-view
out=target/rig-view
case "$(uname -s)/$(uname -m)" in
    Linux/*)
        "$demo/build.sh"
        run=("$demo/native.sh" --crowd)
        ;;
    Darwin/arm64)
        "$demo/metal.sh" --benchmark-build
        out=target/rig-view-metal
        run=(./profile --crowd)
        ;;
    *) echo "Expected Linux or Apple Silicon macOS" >&2; exit 2 ;;
esac
python3 "$demo/knight.py" --morph
# Keep the last validated pair intact when capture or adapter checks fail.
log=$(mktemp "$out/crowd-run.XXXXXXXX")
echo "Capturing to $log" >&2
if [[ $out == target/rig-view-metal ]]; then
    cp target/rig-view/web/{morph.glb,knight.rgba} "$out/web/"
    (cd "$out" && "${run[@]}") | tee "$log"
else
    "${run[@]}" | tee "$log"
fi
if ! summary=$(python3 "$demo/crowd_report.py" "$log" "$1"); then
    echo "Report rejected. Raw log retained at $log. Previous results unchanged." >&2
    exit 1
fi
report=$(mktemp "$out/crowd-report.XXXXXXXX")
printf '%s\n' "$summary" > "$report"
mv "$log" "$out/crowd.log"
mv "$report" "$out/crowd.json"
cat "$out/crowd.json"
