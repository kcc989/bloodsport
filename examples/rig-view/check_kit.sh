#!/usr/bin/env bash
# Opt-in Linux source-kit check. There is no checkout fallback in the project.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
export WGPU_HOME=$(realpath "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/kit.tar.gz
export RIG_SDK="$stage/install"
selection=(--package gfx --package animation --package assets --gfx-adapter lit --gfx-adapter native)
tools/cli/bloodsport kit "$kit" --with-hosts
tools/cli/bloodsport kit "$kit" --install "$RIG_SDK" "${selection[@]}"
tools/cli/bloodsport kit "$kit" --audit "$RIG_SDK" "${selection[@]}" >"$stage/before"
mkdir -p "$stage/project/examples/skin"
cp -R examples/rig-view "$stage/project/examples/"
cp examples/skin/fixture.py "$stage/project/examples/skin/"
if [[ ${1:-} == --crowd && -f target/Knight.glb ]]; then
    mkdir -p "$stage/project/target"
    cp target/Knight.glb "$stage/project/target/"
fi
(
    cd "$stage/project"
    unset RIG_SHELL RIG_KNIGHT RIG_STUDIO RIG_MORPH RIG_PAINT RIG_LOD RIG_FRAMES RIG_COOKED
    if [[ ${1:-} == --crowd ]]; then
        examples/rig-view/crowd.sh --allow-software
        python3 examples/rig-view/check_report.py target/rig-view/crowd.log
        python3 examples/rig-view/check_dense.py --crowd
        mkdir -p "$root/target/rig-view"
        cp target/rig-view/crowd.{log,json} target/rig-view/crowd-web.json "$root/target/rig-view/"
        exit 0
    fi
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
tools/cli/bloodsport kit "$kit" --audit "$RIG_SDK" "${selection[@]}" >"$stage/after"
cmp "$stage/before" "$stage/after"
