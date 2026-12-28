#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
backend=backends/physics-rapier
out=$PWD/target/lockgate
manifest=$backend/Cargo.toml
sh packages/nav/build.sh
sh backends/nav-web/build-steering.sh
cargo build --release --locked --manifest-path "$manifest" --target-dir "$backend/target"
cargo build --release --locked --target wasm32-unknown-unknown --manifest-path "$manifest" --target-dir "$backend/target/lockgate"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$out" "$stage/physics/native" "$stage/nav/lib" "$stage/audio_sdk" "$stage/demo" "$stage/nav_web"
cp "$backend/target/release/libbloodsport_rapier.a" "$stage/physics/native/"
cp "$backend/target/lockgate/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$out/solver.wasm"
cp target/avoid.wasm "$out/"
cp backends/nav-web/*.mjs backends/nav-web/*.json backends/nav-web/prepare-generator.py "$out/"
cp backends/nav-web/*.blood "$stage/nav_web/"
cp packages/physics/*.blood "$stage/physics/"
cp packages/nav/*.blood "$stage/nav/"
cp packages/nav/lib/libbs_detour.a "$stage/nav/lib/"
cp packages/audio/*.blood "$stage/audio_sdk/"
cp -r vendor/blood/pkg/audio "$stage/audio"
cp -r backends/audio-sdl "$stage/sdl"
cp examples/lockgate/package.native "$stage/demo/package.blood"
cp examples/lockgate/native.blood "$stage/demo/backend.blood"
cp examples/lockgate/sound.blood examples/lockgate/clearance.blood "$stage/demo/"
sed 's/ EXTRA/,audio_sdl.Host,Timer/;s/ ROUTE//;s/ PATCH/,audio_sdl.Host/' examples/lockgate/simulation.blood.in examples/lockgate/crowd.blood.in examples/lockgate/junction.blood.in examples/lockgate/connector.blood.in examples/lockgate/grade.blood.in examples/lockgate/shuttle.blood.in examples/lockgate/slalom.blood.in > "$stage/demo/simulation.blood"
echo 'Workspace {toolchain:"0.0.25",members:["physics","nav","audio","audio_sdk","demo","sdl"]}' > "$stage/workspace.blood"
(cd "$stage" && "$blood" check && "$blood" build lockgate --emit cdylib --release -o "$out/run.so")
python3 examples/lockgate/native.py
cp packages/nav/package.web "$stage/nav/package.blood"
cp examples/lockgate/package.web "$stage/demo/package.blood"
cp examples/lockgate/web.blood "$stage/demo/backend.blood"
sed 's/ EXTRA/,nav_web.Browser,Player/;s/ ROUTE/,nav_web.Browser/;s/ PATCH/,Player/' examples/lockgate/simulation.blood.in examples/lockgate/crowd.blood.in examples/lockgate/junction.blood.in examples/lockgate/connector.blood.in examples/lockgate/grade.blood.in examples/lockgate/shuttle.blood.in examples/lockgate/slalom.blood.in > "$stage/demo/simulation.blood"
echo 'Workspace {toolchain:"0.0.25",members:["physics","nav","audio","audio_sdk","demo","nav_web"]}' > "$stage/workspace.blood"
(cd "$stage" && "$blood" check && "$blood" build lockgate --target wasm32-unknown-unknown --emit cdylib --release -o "$out/run.wasm")
cp backends/audio-web/output.mjs backends/audio-web/queue-processor.mjs "$out/"
cp examples/lockgate/*.html examples/lockgate/*.mjs "$out/"
cd "$out"
npm ci --ignore-scripts --no-audit --no-fund
python3 prepare-generator.py
# Workers lack the document import map. Resolve only the staged local imports.
mkdir -p worker
for file in engine.mjs host.mjs recipe.mjs recipe-generator.mjs steering.mjs; do
    sed -e 's|"recast-navigation"|"../node_modules/@recast-navigation/core/dist/index.mjs"|g' \
        -e "s|'@recast-navigation/core'|'../node_modules/@recast-navigation/core/dist/index.mjs'|g" \
        -e 's|^await init();|import wasm from "../node_modules/@recast-navigation/wasm/dist/recast-navigation.wasm-compat.js"; await init(wasm);|' \
        "$file" >"worker/$file"
done
