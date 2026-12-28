#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
WGPU_HOME=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
export WGPU_HOME
demo=$root/examples/mesh/route
cd target/route
program=native packages=()
if [[ ${1:-} == --window ]]; then
  program=window
  packages=("$root"/packages/{input,platform} "$root"/backends/{platform-native,gfx-window})
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/route"
cp "$root/examples/mesh/main.blood" "$stage/route/mesh.blood"
cp "$demo"/{scene,shapes,path}.blood "$demo"/native/map.blood "$demo/$program"/*.blood "$stage/route/"
export PATH="$root/.tools/blood:$PATH"
bash "$root/backends/gfx-native/build.sh" "$PWD/$program" mesh_demo.main \
  "$root"/packages/{assets,gfx,nav,bnav} "$root/backends/bloodshot-core" "$stage/route" ${packages[@]+"${packages[@]}"}
"./$program"
