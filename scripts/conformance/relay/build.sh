#!/usr/bin/env bash
# This script runs in the generated application with no source checkout.
set -euo pipefail
cd "$(dirname "$0")"
test -f sdk/sdk.lock.json
(cd sdk && sha256sum --quiet -c SHA256SUMS)
web=$PWD/target/relay/web
mkdir -p "$web"
blood check
blood build rig_view --target wasm32-unknown-unknown --emit cdylib -o "$web/mission.wasm"
cp sdk/backends/platform-web/host.js sdk/backends/audio-web/output.mjs \
   sdk/backends/gfx-web/lit.{js,wgsl} examples/relay/{app.js,index.html,pressure.js,pressure.html} \
   sdk/vendor/bloodshot/{LICENSE,THIRD-PARTY-NOTICES.md} "$web"
python3 fixture.py > "$web/robot.glb"
node abi.mjs >target/relay/abi.json
echo "Ready in $web"
