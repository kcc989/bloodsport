#!/usr/bin/env bash
# Manual Linux validation, including optional hosts. Never run in default CI.
set -euo pipefail
# Bound compiler, network and device waits for this opt-in Linux job.
if [[ ${1:-} != --under-timeout ]]; then
    exec timeout --kill-after=15s "${BLOODSPORT_FULL_TIMEOUT:-900s}" bash "$0" --under-timeout
fi
cd "$(dirname "$0")/.."
: "${WGPU_HOME:?Set WGPU_HOME to the extracted wgpu-native release prefix}"
export BLOOD=$(realpath "${BLOOD:-.tools/blood/blood}")
export PATH="$(dirname "$BLOOD"):$PATH"
export CHROMIUM=${CHROMIUM:-/usr/bin/chromium}
# Keep npm downloads writable on build hosts with a read-only HOME.
if [[ -z ${npm_config_cache:-${NPM_CONFIG_CACHE:-}} ]]; then
    export npm_config_cache="$PWD/target/npm-cache"
fi
python3 scripts/workspace.py | cmp - workspace.blood
scripts/check.sh
python3 scripts/check-independent.py
scripts/check-sdk.sh
python3 scripts/conformance/test_check.py
python3 scripts/conformance/test_matrix.py
examples/probe/build.sh
python3 examples/probe/check.py
python3 tools/cli/test_adapter.py
python3 tools/cli/test_projects.py
examples/audio-sdl/run.sh
BLOOD_SOURCE="$PWD/vendor/blood" examples/audio/run.sh
python3 examples/audio/browser.py
examples/draw/build.sh
python3 tools/cli/test_capture.py
python3 tools/cli/test_renderer.py
python3 examples/draw/check_web.py
examples/mesh/build.sh
python3 examples/mesh/check_web.py
examples/skin/build.sh
python3 examples/skin/check_web.py
examples/rig-view/build.sh
examples/rig-view/native.sh
python3 examples/rig-view/check_web.py --compare
python3 scripts/check-platform.py
examples/nav-web/run.sh
examples/physics/verify.sh --web
python3 examples/physics/browser_test.py
CARGO_TARGET_DIR="$PWD/backends/physics-rapier/target" python3 tools/cli/test_portable.py
CARGO_TARGET_DIR="$PWD/backends/physics-rapier/target" examples/interactive-platform/build.sh
node examples/interactive-platform/test.mjs
python3 examples/interactive-platform/check_web.py
examples/relay/build.sh
python3 examples/relay/check_web.py
SDL_AUDIODRIVER=dummy "$BLOOD" test
