#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
blood=$(realpath "${BLOOD:-.tools/blood/blood}")
export PATH="$(dirname "$blood"):$PATH"
scripts/vendor.sh
python3 scripts/check-reuse.py
python3 packages/math/extract.py | cmp - packages/math/upstream.blood
python3 backends/bloodshot-core/verify.py
(cd vendor/blood/pkg/audio/core && shasum -a 256 -c ../../../../../packages/audio/core.sha256)
packages/audio/extract.sh | cmp - packages/audio/region.blood
BLOOD_SOURCE="$PWD/vendor/blood/extract" packages/audio/extract-ring.sh | cmp - packages/audio/ring.blood
BLOOD_SOURCE="$PWD/vendor/blood/extract" packages/audio/extract-curve.sh | cmp - packages/audio/curve.blood
mkdir -p target
"$blood" check
python3 scripts/check-web-manifests.py
# Keep display servers optional. Typecheck the whole registry above.
"$blood" test backends/{bloodshot-core,headless,platform-web} \
    examples/{animation,audio,courier,custom-world,draw,hello,mesh,nav,platformer,probe,volley} extras \
    packages/{animation,assets,audio,bbox3d,bnav,gfx,input,math,nav,physics,physics/character,physics/rig,physics/sensing,platform,scene} tools/cli/{app,dispatch} tools/inspector vendor/blood/pkg/audio
"$blood" run nav_demo.main
"$blood" run courier.main
"$blood" run demo.main
"$blood" build audio_demo.main -o target/mix
(cd target && ./mix && python3 ../examples/audio/check.py output.wav)
"$blood" build hello.main -o target/hello
target/hello
"$blood" build hello.main --emit staticlib -o target/libphase.a
clang examples/hello/check.c target/libphase.a -lm -lpthread -o target/check
target/check
"$blood" build hello.main --target wasm32-unknown-unknown --emit cdylib -o target/phase.wasm
node examples/hello/check.mjs target/phase.wasm
# Each CLI run stages only the selected application's dependencies.
python3 tools/cli/test_cli.py
python3 tools/cli/test_api.py
