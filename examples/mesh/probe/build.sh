#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
demo=examples/mesh/probe
out=$root/target/probe
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$out/cargo}"
export PATH="$root/.tools/blood:$PATH"
mkdir -p "$out/web"
python3 backends/bloodshot-core/verify.py
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage"/{demo,physics/native}
cp -R backends/bloodshot-core packages/{assets,gfx} "$stage/"
cp packages/physics/*.blood "$stage/physics/"
cp "$demo"/probe.blood examples/mesh/{main,exports,route/shapes,route/shapes_exports}.blood "$stage/demo/"
cp "$demo/exports.blood" "$stage/demo/probe_exports.blood"
cp "$demo/package.web" "$stage/demo/package.blood"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core","assets","gfx","physics","demo"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood test gfx &&
  blood build mesh_demo --target wasm32-unknown-unknown --emit cdylib -o "$out/web/app.wasm")
cargo build --release --locked --target wasm32-unknown-unknown --manifest-path backends/physics-rapier/Cargo.toml
cargo build --release --locked --manifest-path backends/physics-rapier/Cargo.toml
cp "$CARGO_TARGET_DIR"/wasm32-unknown-unknown/release/bloodsport_rapier.wasm "$out/web/solver.wasm"
cp "$CARGO_TARGET_DIR"/release/libbloodsport_rapier.a "$stage/physics/native/"
cp "$demo/package.blood" "$stage/demo/package.blood"
(cd "$stage" && blood build mesh_demo --emit cdylib --emit-header "$out/lab.h" -o "$out/liblab.so")
python3 examples/mesh/cube.py > "$out/web/cube.glb"
cp backends/gfx-web/{list.wgsl,list.js,post.js,readback.js} "$demo"/{app.js,index.html,edges.wgsl} vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/web/"
