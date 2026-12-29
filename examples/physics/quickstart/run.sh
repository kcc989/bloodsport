#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
out="$PWD/target/physics-workshop"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
tools/cli/bloodsport kit --with-hosts "$work/source.tar.gz"
tools/cli/bloodsport kit --install "$work/sdk" --package physics --package character "$work/source.tar.gz"
mkdir "$work/app"
cp examples/physics/quickstart/demo.blood.in "$work/app/demo.blood"
cp examples/physics/quickstart/tune.blood.in "$work/app/tune.blood"
cp examples/physics/quickstart/package.blood.in "$work/app/package.blood"
cp examples/physics/quickstart/{cadence.py,pair.json,tune.html,tune.mjs,tune.py,replay.py,lab.py,render.py,index.html,lab.mjs} "$work/"
cd "$work"
echo 'Workspace { members: ["app","sdk/packages/bbox3d","sdk/packages/physics","sdk/packages/physics/character"] }' >workspace.blood
blood check
blood build workshop --emit cdylib -o workshop.so
if [[ " $* " == *" --web "* ]]; then
    blood build workshop --target wasm32-unknown-unknown --emit cdylib -o workshop.wasm
fi
python3 replay.py "$@"
if [[ " $* " == *" --lab "* ]]; then
    python3 lab.py --capture
    mkdir -p "$out"
    cp lab.py workshop.so native-*.png "$out/"
    echo "Native lab ready in $out"
    if [[ -f workshop.wasm ]]; then
        python3 render.py
        mkdir -p "$out/web"
        cp chromium-*.png "$out/"
        cp index.html lab.mjs workshop.wasm "$out/web/"
        echo "Web lab ready in $out/web"
    fi
fi
if [[ " $* " == *" --tune "* ]]; then
    flags=()
    if [[ -f workshop.wasm ]]; then flags+=(--web); fi
    python3 tune.py "${flags[@]}"
    python3 cadence.py "${flags[@]}"
    mkdir -p "$out"
    cp cadence.py tune.py pair.json workshop.so "$out/"
    if [[ -f workshop.wasm ]]; then
        mkdir -p "$out/web"
        cp pair.png tuning.png "$out/"
        cp tune.html tune.mjs workshop.wasm "$out/web/"
        echo "Tuning lab ready in $out/web/tune.html"
    fi
fi
