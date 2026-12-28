#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
backend=backends/physics-rapier
out=$PWD/target/lockgate
manifest=$backend/Cargo.toml
cargo build --release --locked --manifest-path "$manifest" --target-dir "$backend/target"
cargo build --release --locked --target wasm32-unknown-unknown --manifest-path "$manifest" --target-dir "$backend/target/lockgate"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$out" "$stage/physics/native" "$stage/audio_sdk" "$stage/demo"
cp "$backend/target/release/libbloodsport_rapier.a" "$stage/physics/native/"
cp "$backend/target/lockgate/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$out/solver.wasm"
cp packages/physics/*.blood "$stage/physics/"
cp -r packages/nav packages/bnav "$stage/"
cp packages/audio/*.blood "$stage/audio_sdk/"
cp -r vendor/blood/pkg/audio "$stage/audio"
cp -r backends/audio-sdl "$stage/sdl"
cp examples/lockgate/package.native "$stage/demo/package.blood"
cp examples/lockgate/native.blood "$stage/demo/backend.blood"
cp examples/lockgate/sound.blood examples/lockgate/clearance.blood examples/lockgate/routes.blood "$stage/demo/"
sed 's/ EXTRA/,audio_sdl.Host,Timer/;s/ PATCH/,audio_sdl.Host/' examples/lockgate/simulation.blood.in examples/lockgate/crowd.blood.in examples/lockgate/junction.blood.in examples/lockgate/connector.blood.in examples/lockgate/grade.blood.in examples/lockgate/shuttle.blood.in examples/lockgate/slalom.blood.in > "$stage/demo/simulation.blood"
echo 'Workspace {toolchain:"0.0.25",members:["physics","nav","bnav","audio","audio_sdk","demo","sdl"]}' > "$stage/workspace.blood"
(cd "$stage" && "$blood" check && "$blood" build lockgate --emit cdylib --release -o "$out/run.so")
python3 examples/lockgate/native.py
cp examples/lockgate/package.web "$stage/demo/package.blood"
cp examples/lockgate/web.blood "$stage/demo/backend.blood"
sed 's/ EXTRA/,Player/;s/ PATCH/,Player/' examples/lockgate/simulation.blood.in examples/lockgate/crowd.blood.in examples/lockgate/junction.blood.in examples/lockgate/connector.blood.in examples/lockgate/grade.blood.in examples/lockgate/shuttle.blood.in examples/lockgate/slalom.blood.in > "$stage/demo/simulation.blood"
echo 'Workspace {toolchain:"0.0.25",members:["physics","nav","bnav","audio","audio_sdk","demo"]}' > "$stage/workspace.blood"
(cd "$stage" && "$blood" check && "$blood" build lockgate --target wasm32-unknown-unknown --emit cdylib --release -o "$out/run.wasm")
cp backends/audio-web/output.mjs backends/audio-web/queue-processor.mjs "$out/"
cp examples/lockgate/*.html examples/lockgate/*.mjs "$out/"
