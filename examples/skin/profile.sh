#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
mkdir -p target/skin
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/animation packages/assets packages/gfx examples/skin/profile "$stage/"
cp examples/skin/frame.blood "$stage/profile/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "animation", "assets", "gfx", "profile"] }' > workspace.blood
python3 "$root/examples/skin/fixture.py" coil.glb
python3 "$root/examples/skin/fixture.py" pair.glb --pair
"$blood" check
"$blood" build skin_demo.main -o measure
for trial in 1 2 3; do
    ./measure
done > "$root/target/skin/times.csv"
python3 "$root/examples/skin/quantiles.py" "$root/target/skin/times.csv"
