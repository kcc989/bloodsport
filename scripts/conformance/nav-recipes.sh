#!/usr/bin/env bash
# Build independent native and browser projects. Only test inputs come from examples.
set -euo pipefail
if [[ ${1:-} != --timed ]]; then
    exec timeout --kill-after=10s 360s bash "$0" --timed
fi
cd "$(dirname "$0")/../.."
root=$PWD
export PATH="$root/.tools/blood:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
sdk=$root/scripts/sdk.py
kit=$stage/host.tar.gz
python3 "$sdk" "$kit" --with-hosts
for package in bloodsport.nav nav_web; do
    mkdir "$stage/$package"
    cd "$stage/$package"
    python3 "$sdk" "$kit" --install sdk --package "$package" >members.json
    python3 "$sdk" "$kit" --audit sdk --package "$package" >audit.json
    python3 - "$package" <<'PY'
import json
from pathlib import Path
import sys

lock = json.loads(Path("audit.json").read_text())
assert set(lock["packages"]) == {sys.argv[1], "bloodsport.nav", "bnav"} and not lock["hosts"]
PY
done
cd "$stage/bloodsport.nav"
mkdir app
cp "$root"/examples/nav/*.blood app/
echo 'Workspace {toolchain:"0.0.25",members:["app","sdk/packages/nav","sdk/packages/bnav"]}' >workspace.blood
blood check
blood build nav_demo --release --emit cdylib -o recipes.so
export BS_NAV_RECIPE_LIB=$PWD/recipes.so
cd "$stage/nav_web"
echo 'Workspace {toolchain:"0.0.25",members:["sdk/backends/nav-web","sdk/packages/nav","sdk/packages/bnav"]}' >workspace.blood
blood check
mkdir -p target web/check
blood build nav_web --target wasm32-unknown-unknown --release --emit cdylib -o target/nav.wasm
cp "$root"/examples/nav-web/{browser.py,proof.mjs,client.mjs} web/check/
python3 web/check/browser.py
