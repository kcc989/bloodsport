#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
fetch=0
web=0
for arg in "$@"; do
    case "$arg" in
        --fetch) fetch=1 ;;
        --web) web=1 ;;
        *) echo "Usage: rigs.sh [--fetch] [--web]" >&2; exit 2 ;;
    esac
done
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
python3 backends/bloodshot-core/verify.py
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R backends/bloodshot-core packages/assets packages/animation "$stage/"
mkdir "$stage/demo"
cp examples/assets/rigs/main.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core", "assets", "animation", "demo"] }' > workspace.blood
echo 'Package { name:"asset_demo", entry:"asset_demo.main", caps:[.Fs,.Stdio], deps:[Dep {name:"animation"},Dep {name:"assets"},Dep {name:"bloodshot"}] }' > demo/package.blood
"$blood" check
"$blood" test
"$blood" build asset_demo.main -o inspect
for model in CesiumMan RiggedFigure Fox RecursiveSkeletons; do
    name=$model.glb
    path=$model/glTF-Binary/$name
    if [[ -f "$root/target/assets/$name" ]]; then
        cp "$root/target/assets/$name" .
    elif (( fetch )); then
        curl --fail --silent --show-error --location --max-filesize 1048576 \
          "https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/6927e3f720516e33929f0361d564a2c075f4b3d2/Models/$path" -o "$name"
    else
        echo "Missing target/assets/$name. Supply the pinned file or opt in with --fetch." >&2
        exit 1
    fi
done
sha256sum -c "$root/examples/assets/rigs/samples.sha256"
./inspect
if (( web )); then python3 "$root/examples/assets/rigs/check.py"; fi
