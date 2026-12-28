#!/usr/bin/env bash
set -euo pipefail
: "${1:?Pass a new project directory}"
mkdir -- "$1"
project=$(realpath "$1")
cd "$(dirname "$0")/../../.."
export PATH="$PWD/.tools/blood:$PATH"
kit="$project/kit.tar.gz"
choices=(--package physics --package animation)
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$project/sdk" "${choices[@]}"
mkdir "$project/app" "$project/web"
here=scripts/conformance/stride
cp "$here"/{main.blood,turn.blood,package.blood} "$project/app/"
cp "$here"/{conformance.json,index.html,turn.html} "$project/web/"
cp "$here"/{check.py,turn.py} scripts/conformance/rebuild.py "$project/"
installer=$PWD/scripts/sdk.py
cd "$project"
echo 'Workspace { toolchain: "0.0.25", members: ["app","sdk/packages/animation","sdk/packages/physics","sdk/packages/bbox3d","sdk/backends/bloodshot-core"] }' >workspace.blood
python3 rebuild.py
python3 check.py
python3 turn.py
python3 "$installer" "$kit" --audit "$project/sdk" "${choices[@]}" > audit.json
