#!/usr/bin/env bash
# Opt-in Linux source-kit check. There is no checkout fallback in the project.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
export WGPU_HOME=$(realpath "${WGPU_HOME:?Set WGPU_HOME to wgpu-native 29}")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/kit.tar.gz
export RIG_SDK="$stage/install"
selection=(--package gfx --package animation --package assets --gfx-adapter lit)
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$RIG_SDK" "${selection[@]}"
python3 scripts/sdk.py "$kit" --audit "$RIG_SDK" "${selection[@]}" >"$stage/before"
mkdir -p "$stage/project/examples/skin"
cp -R examples/rig-view "$stage/project/examples/"
cp examples/skin/fixture.py "$stage/project/examples/skin/"
(
    cd "$stage/project"
    unset RIG_SHELL RIG_KNIGHT RIG_STUDIO RIG_MORPH RIG_PAINT RIG_LOD RIG_FRAMES RIG_COOKED
    examples/rig-view/build.sh
    if [[ ${1:-} == --reuse ]]; then
        RIG_CPU=0 RIG_LOW=0 examples/rig-view/native.sh --reuse | tee target/rig-view/reuse.log
        python3 examples/rig-view/check_reuse.py
    fi
    RIG_CPU=0 RIG_LOW=0 examples/rig-view/native.sh
    python3 examples/rig-view/check_web.py --compare
    RIG_CPU=1 RIG_LOW=1 examples/rig-view/native.sh
    python3 examples/rig-view/check_web.py --compare --cpu --low
)
python3 scripts/sdk.py "$kit" --audit "$RIG_SDK" "${selection[@]}" >"$stage/after"
cmp "$stage/before" "$stage/after"
