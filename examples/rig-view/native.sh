#!/usr/bin/env bash
# Offscreen checks, or a window with --window. Run build.sh first.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk=$(cd "${RIG_SDK:-$root}" && pwd)
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
out=$root/target/rig-view
program=native packages=()
if [[ ${1:-} == --window ]]; then
  shift
  program=window
  packages=("$sdk/packages"/{input,platform} "$sdk/backends"/{platform-native,gfx-window})
fi
if [[ -z ${BLOOD:-} && -x $root/.tools/blood/blood ]]; then export BLOOD=$root/.tools/blood/blood; fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/rig_view"
cp examples/rig-view/{batch,compact,dynamic,finish,main,morph}.blood "$stage/rig_view/"
if [[ $program == window ]]; then cp examples/rig-view/{native/{kit,rig},window/*}.blood "$stage/rig_view/"
else cp examples/rig-view/native/*.blood "$stage/rig_view/"; fi
bash "$sdk/backends/gfx-native/build.sh" "$out/$program" rig_view.main "$sdk/backends/bloodshot-core" \
    "$sdk/packages"/{assets,animation,gfx} "$stage/rig_view" ${packages[@]+"${packages[@]}"}
rm -rf "$stage"
cd "$out"
mkdir -p {paint,frames,morph,cooked,studio,shell,robot,preview,knight,knight-low}-{gpu,cpu}-{512,1024} spot many
exec "./$program" "$@"
