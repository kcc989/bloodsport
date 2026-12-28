#!/usr/bin/env bash
# Exercise the existing spring, rope and portable graph clients without a renderer.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 1 && -n $1 && ! -e $1 && ! -L $1 ]] || {
    echo 'Usage: scripts/conformance/radial.sh NEW_EXTERNAL_DIRECTORY' >&2
    exit 2
}
out=$(realpath -m -- "$1")
[[ "$out/" != "$PWD/"* ]] || { echo 'Choose a directory outside the checkout.' >&2; exit 2; }
export PATH="$PWD/.tools/blood:/usr/lib/llvm-19/bin:$PATH"
[[ -x $PWD/.tools/blood/blood ]] || scripts/bootstrap.sh
export CHROMIUM=${CHROMIUM:-/usr/bin/chromium}
[[ -x $CHROMIUM ]] || { echo 'Set CHROMIUM to the Chromium executable.' >&2; exit 2; }
python3 -c 'from playwright.sync_api import sync_playwright'
mkdir -- "$out"
kit=$out/kit.tar.gz
python3 scripts/sdk.py "$kit" --with-hosts
python3 scripts/sdk.py "$kit" --install "$out/sdk" --package physics
audit() { python3 scripts/sdk.py "$kit" --audit "$out/sdk" --package physics; }
audit > "$out/before.json"
mkdir "$out/app" "$out/web"
cp examples/physics/{rope,spring,radial,rig}.blood "$out/app/"
cp examples/physics/{rope,spring,radial}.py scripts/conformance/{rebuild,check_radial}.py "$out/"
(
    cd "$out"
    python3 - <<'PY'
import json
from pathlib import Path
kit = json.loads(Path("before.json").read_text())
assert set(kit["packages"]) == set(kit["hosts"]) == {"physics"}
config = dict(name="drop_demo", packages=["physics"], profile="radial")
Path("web/conformance.json").write_text(json.dumps(config))
Path("workspace.blood").write_text('Workspace {toolchain:"' + kit["toolchain"] +
                                   '",members:["app","sdk/packages/physics"]}\n')
for target in ("blood", "web"):
    link = 'common: Link {ld_flags:["--allow-undefined","--export-memory"]},' if target == "web" else ""
    Path("app/package." + target).write_text('''Package {
        name:"drop_demo"
        deps:[Dep {name:"physics",caps:[.Scheduler]}]
        ffi:Ffi {''' + link + '''symbols:["rope_trial","spring_trial","radial_*","rig_*","sample_rig"]}
    }
''')
PY
    timeout 720s python3 rebuild.py
    timeout 120s python3 check_radial.py
)
audit > "$out/after.json"
cmp "$out/before.json" "$out/after.json"
