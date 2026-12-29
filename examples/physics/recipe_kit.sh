#!/usr/bin/env bash
# Build a single external consumer using only a committed physics source kit.
set -euo pipefail
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
kit="$stage/source.tar.gz"
tools/cli/bloodsport kit --with-hosts "$kit"
tools/cli/bloodsport kit --install "$stage/sdk" --package physics "$kit"
tools/cli/bloodsport kit --audit "$stage/sdk" --package physics "$kit"
mkdir "$stage/app"
cp examples/physics/{recipe,stream}.blood "$stage/app/"
cp examples/physics/{recipe,stream}.py "$stage/"
cd "$stage"
echo 'Workspace { members: ["app","sdk/packages/bbox3d","sdk/packages/physics"] }' >workspace.blood
cat >app/package.blood <<'PKG'
Package {
    name: "drop_demo"
    caps: [.Scheduler]
    deps: [Dep { name: "physics", source: .Path { path: "../sdk/packages/physics" }, caps: [.Scheduler] }]
    ffi: Ffi { symbols: ["chunk_trace","chunk_setup","chunk_steps","chunk_close","stream_trace","stream_cycle","recipe_write","recipe_load"] }
}
PKG
blood check
blood build drop_demo --emit cdylib -o drop.so
if [[ ${1:-} == --web ]]; then
  blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o drop.wasm
fi
python3 recipe.py ./drop.so --stream "$@"
