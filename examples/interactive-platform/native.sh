#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
if [[ -n ${WGPU_HOME:-} ]]; then WGPU_HOME=$(realpath "$WGPU_HOME"); export WGPU_HOME; fi
out=$root/target/interactive-platform/native
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/target/interactive-platform/cargo}"
cargo build --locked --release --manifest-path backends/physics-rapier/Cargo.toml
mkdir -p "$out"/{packages/physics/native,app}
for package in gfx input physics; do
    mkdir -p "$out/packages/$package"
    cp packages/"$package"/*.blood "$out/packages/$package/"
done
cp "$CARGO_TARGET_DIR/release/libbloodsport_rapier.a" "$out/packages/physics/native/"
example=$root/examples/interactive-platform
sed '/common: Link/d' "$example/package.web" > "$out/app/package.blood"
cp "$example/scene.blood" "$out/app/"
cd "$out"
echo 'Workspace { toolchain: "0.0.25", members: ["packages/gfx", "packages/input", "packages/physics", "app"] }' > workspace.blood
blood check
blood build launch --emit cdylib --emit-header scene.h -o libscene.so
if [[ ${1:-} == --library ]]; then exit 0; fi
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
shader=$root/vendor/bloodshot/src/linux/geometry.wgsl.inc
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/launch"
# A Blood program cannot call an exported function, and its functions name the solver as a need.
sed '/^@export/d;s/-> i32 {$/-> i32 needs { physics.Solver } {/' "$example/scene.blood" > "$stage/launch/scene.blood"
cp "$example"/window/*.blood "$stage/launch/"
bash "$root/backends/gfx-native/build.sh" "$out/launch" launch.main "$root"/packages/{gfx,input,platform} \
    "$out/packages/physics" "$root"/backends/{platform-native,gfx-window} "$stage/launch"
rm -rf "$stage"
if [[ ${1:-} == --build ]]; then exit 0; fi
exec ./launch "$shader" "$@"
