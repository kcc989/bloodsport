#!/usr/bin/env bash
# This script runs in the generated application with no source checkout.
set -euo pipefail
cd "$(dirname "$0")"
test -f sdk/sdk.lock.json
(cd sdk && sha256sum --quiet -c SHA256SUMS)
web=$PWD/target/relay/web
mkdir -p "$web"
cargo build --locked --release --manifest-path sdk/backends/physics-rapier/Cargo.toml \
    --target wasm32-unknown-unknown --target-dir "${CARGO_TARGET_DIR:-$PWD/target/cargo}"
cp "${CARGO_TARGET_DIR:-$PWD/target/cargo}/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$web/solver.wasm"
blood check
for pair in rig_view:mission nav_web:nav; do
    blood build "${pair%:*}" --target wasm32-unknown-unknown --emit cdylib -o "$web/${pair#*:}.wasm"
done
cp sdk/backends/nav-web/{package.json,package-lock.json,host.mjs} \
   sdk/backends/platform-web/host.js sdk/backends/audio-web/output.mjs \
   sdk/backends/gfx-web/lit.{js,wgsl} examples/relay/{app.js,index.html,pressure.js,pressure.html} \
   sdk/vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$web"
(cd "$web" && npm ci --ignore-scripts --no-audit --no-fund)
python3 fixture.py > "$web/robot.glb"
node abi.mjs >target/relay/abi.json
echo "Ready in $web"
