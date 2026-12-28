#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
[[ $# == 1 && -n $1 && ! -e $1 && ! -L $1 ]] || { echo "Choose a new project directory." >&2; exit 2; }
out=$(realpath -m -- "$1")
[[ "$out/" != "$root/"* ]] || { echo "Choose a project outside the checkout." >&2; exit 2; }
export PATH="$root/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
[[ -x .tools/blood/blood ]] || scripts/bootstrap.sh
mkdir "$out"
kit=$out/kit.tar.gz
selection=(--package physics --package bloodsport.nav --package assets)
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$out/sdk" "${selection[@]}"
audit() { python3 "$root/scripts/sdk.py" "$kit" --audit "$out/sdk" "${selection[@]}"; }
audit > "$out/before.json"
mkdir "$out/app"
cp scripts/conformance/causeway/*.blood "$out/app/"
cp scripts/conformance/causeway/{build.sh,check_hosts.py,run.py,normal.txt,express.txt} "$out/"
cd "$out"
python3 - <<'PY'
from pathlib import Path
import json
lock = json.loads(Path("before.json").read_text())
assert set(lock["packages"]) == {"physics", "bloodsport.nav", "assets", "bloodshot"}
assert set(lock["hosts"]) == {"physics", "bloodsport.nav", "assets"}
assert {name for name, pkg in lock["packages"].items() if pkg["allow_ffi"]} == {"physics", "bloodsport.nav"}
assert not any(pkg["caps"] for pkg in lock["packages"].values())
members = ["app"] + ["sdk/" + p["path"] for p in lock["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"'+lock["toolchain"]+'",members:'+json.dumps(members)+'}\n')
PY
timeout 600s ./build.sh
timeout 60s python3 run.py --check
audit > after.json
cmp before.json after.json
