#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
root=$PWD
out=$root/target/relay
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/backends/physics-rapier/target}"
cargo build --release --locked --target wasm32-unknown-unknown --manifest-path backends/physics-rapier/Cargo.toml
mkdir -p "$out/web"
cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$out/web/solver.wasm"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/app"
cp examples/relay/package.web "$stage/app/package.blood"
cp examples/relay/mission.blood examples/rig-view/main.blood "$stage/app"
cp -R backends/bloodshot-core "$stage/"
for pkg in assets animation gfx input physics; do
    mkdir "$stage/$pkg"
    cp packages/"$pkg"/*.blood "$stage/$pkg/"
done
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core","assets","animation","gfx","input","physics","app"] }' > "$stage/workspace.blood"
(cd "$stage" && blood check && blood build rig_view --target wasm32-unknown-unknown --emit cdylib -o "$out/web/mission.wasm")
cp -R backends/nav-web "$stage/nav"
(cd "$stage/nav" && blood build nav_web --target wasm32-unknown-unknown --emit cdylib -o "$out/web/nav.wasm" &&
    npm ci --ignore-scripts --no-audit --no-fund)
cp -R "$stage/nav/node_modules" "$out/web/"
cp examples/relay/{index.html,app.js} backends/gfx-web/lit.{js,wgsl} backends/platform-web/host.js \
    backends/nav-web/host.mjs backends/audio-web/output.mjs vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/web/"
python3 examples/rig-view/fixture.py > "$out/web/robot.glb"
