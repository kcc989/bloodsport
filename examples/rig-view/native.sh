#!/usr/bin/env bash
# Offscreen checks in Blood, or the C window with --window. Run build.sh first.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk=$(cd "${RIG_SDK:-$root}" && pwd)
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
out=$root/target/rig-view
if [[ ${1:-} == --window ]]; then
  shift
  wgpu=$(realpath "$WGPU_HOME")
  platform=$sdk/backends/platform-native
  cd "$out"
  clang -O2 -std=c23 -Wall --embed-dir="$sdk/backends/gfx-web" -I. -I"$platform" \
      -I"$sdk/vendor/bloodshot/src/linux" -I"$wgpu/include" -I"$sdk/backends/gfx-wgpu" \
      "$root/examples/rig-view/window.c" "$platform/window.c" -lSDL2 -L. -L"$wgpu/lib" -lrig -lwgpu_native -o window
  export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  exec ./window "$@"
fi
if [[ -z ${BLOOD:-} && -x $root/.tools/blood/blood ]]; then export BLOOD=$root/.tools/blood/blood; fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/rig_view"
cp examples/rig-view/{batch,compact,dynamic,finish,main,morph}.blood examples/rig-view/native/*.blood "$stage/rig_view/"
bash "$sdk/backends/gfx-native/build.sh" "$out/native" rig_view.main "$sdk/backends/bloodshot-core" \
    "$sdk/packages"/{assets,animation,gfx} "$stage/rig_view"
rm -rf "$stage"
cd "$out"
mkdir -p {paint,frames,morph,cooked,studio,shell,robot,preview,knight,knight-low}-{gpu,cpu}-{512,1024} spot many
exec ./native "$@"
