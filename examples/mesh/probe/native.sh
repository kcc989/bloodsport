#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
WGPU_HOME=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
export WGPU_HOME
demo=$root/examples/mesh/probe
cargo=$(realpath "${CARGO_TARGET_DIR:-target/probe/cargo}")
cd target/probe
program=native packages=()
if [[ ${1:-} == --window ]]; then
  program=window
  packages=("$root"/packages/{input,platform} "$root"/backends/{platform-native,gfx-window})
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/probe" "$stage/physics/native"
cp "$root/examples/mesh/main.blood" "$stage/probe/mesh.blood"
cp "$root/examples/mesh/route/shapes.blood" "$demo/probe.blood" "$demo"/native/panel.blood "$demo/$program"/*.blood "$stage/probe/"
cp "$root"/packages/physics/*.blood "$stage/physics/"
cp "$cargo/release/libbloodsport_rapier.a" "$stage/physics/native/"
export PATH="$root/.tools/blood:$PATH"
bash "$root/backends/gfx-native/build.sh" "$PWD/$program" mesh_demo.main \
  "$root"/packages/{assets,gfx} "$root/backends/bloodshot-core" "$stage/physics" "$stage/probe" ${packages[@]+"${packages[@]}"}
"./$program"
