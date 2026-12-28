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
assert set(lock["packages"]) == set(lock["hosts"]) == {sys.argv[1]}
PY
done
cd "$stage/bloodsport.nav"
mkdir app
cp "$root"/examples/nav/*.blood app/
echo 'Workspace {toolchain:"0.0.25",members:["app","sdk/packages/nav"]}' >workspace.blood
sh sdk/packages/nav/build.sh
blood check
blood build nav_demo --release --emit cdylib -o recipes.so
export BS_NAV_RECIPE_LIB=$PWD/recipes.so
cd "$stage/nav_web/sdk/backends/nav-web"
cp "$root"/examples/nav-web/{browser.py,proof.mjs} .
blood check
blood build nav_web --target wasm32-unknown-unknown --emit cdylib -o nav.wasm
export npm_config_cache=${npm_config_cache:-${NPM_CONFIG_CACHE:-$stage/npm}}
npm ci --ignore-scripts --no-audit --no-fund
python3 prepare-generator.py
python3 browser.py
