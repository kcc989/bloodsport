#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
if (( $# < 1 || $# > 2 )) || [[ $# == 2 && $2 != --web ]]; then
    echo "Usage: $0 NEW_DIRECTORY [--web]" >&2
    exit 2
fi
[[ -n $1 && ! -e $1 && ! -L $1 ]] || { echo "Choose a new project directory." >&2; exit 2; }
out=$(realpath -m -- "$1")
[[ "$out/" != "$root/"* ]] || { echo "Choose a project outside the checkout." >&2; exit 2; }
export PATH="$root/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
[[ -x .tools/blood/blood ]] || scripts/bootstrap.sh
mkdir "$out"
kit=$out/kit.tar.gz
selection=(--package physics --package bloodsport.nav --package assets)
if [[ ${2:-} == --web ]]; then
    cp scripts/conformance/causeway/{browser.py,browser.blood.in,trip.mjs,build-web.sh} "$out/"
fi
tools/cli/bloodsport kit "$kit" --with-hosts
tools/cli/bloodsport kit "$kit" --install "$out/sdk" "${selection[@]}"
audit() { "$root/tools/cli/bloodsport" kit "$kit" --audit "$out/sdk" "${selection[@]}"; }
audit > "$out/before.json"
mkdir "$out/app"
cp scripts/conformance/causeway/*.blood "$out/app/"
cp scripts/conformance/causeway/{build.sh,overlap.py,run.py,normal.txt,express.txt} "$out/"
cd "$out"
python3 - <<'PY'
from pathlib import Path
import json
lock = json.loads(Path("before.json").read_text())
assert set(lock["packages"]) == {"physics", "bloodsport.nav", "bnav", "assets", "bloodshot", "bbox3d"}
assert set(lock["hosts"]) == {"assets"}
assert not any(pkg["allow_ffi"] for pkg in lock["packages"].values())
assert {name for name, pkg in lock["packages"].items() if pkg["caps"]} == {"physics", "bbox3d"}
members = ["app"] + ["sdk/" + p["path"] for p in lock["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"'+lock["toolchain"]+'",members:'+json.dumps(members)+'}\n')
PY
timeout 600s ./build.sh
timeout 60s python3 run.py --check
timeout 60s python3 overlap.py
if [[ ${2:-} == --web ]]; then
    timeout 600s ./build-web.sh
    timeout 120s python3 browser.py
    timeout 120s python3 browser.py --overlap 4
fi
audit > after.json
cmp before.json after.json
