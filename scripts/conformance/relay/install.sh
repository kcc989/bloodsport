#!/usr/bin/env bash
# Create an editable external application and exercise its standalone build.
set -euo pipefail
: "${1:?Supply a new project directory}"
if (( $# > 2 )) || [[ $# == 2 && $2 != --pressure ]]; then
    echo "Usage: $0 NEW_DIRECTORY [--pressure]" >&2
    exit 2
fi
mkdir -- "$1"
project=$(cd "$1" && pwd)
cd "$(dirname "$0")/../../.."
export PATH="$PWD/.tools/blood:$PATH"
kit="$project/source.tar.gz"
args=()
for package in gfx assets animation physics bloodsport.nav platform_web bloodsport.audio; do
    args+=(--package "$package")
done
tools/cli/bloodsport kit "$kit" --with-hosts
tools/cli/bloodsport kit "$kit" --install "$project/sdk" "${args[@]}"
mkdir -p "$project/app" "$project/examples/relay"
cp examples/relay/package.web "$project/app/package.blood"
cp scripts/conformance/relay/{support,pressure}.blood examples/relay/{mission,route}.blood examples/rig-view/main{,_exports}.blood "$project/app"
cp scripts/conformance/relay/{pressure.js,pressure.html,pressure.py} "$project/examples/relay"
cp examples/relay/{app.js,index.html,check_web.py} "$project/examples/relay"
cp examples/rig-view/fixture.py scripts/conformance/relay/{build.sh,abi.mjs} "$project"
python3 - "$project" <<'PY'
from pathlib import Path
import json
import sys

folder = Path(sys.argv[1])
lock = json.loads((folder / "sdk/sdk.lock.json").read_text())
roots = {"physics", "assets", "gfx", "platform_web", "bloodsport.audio"}
packages = lock["packages"]
if set(lock["hosts"]) != roots - {"physics"} or set(packages) != roots | {"bbox3d", "animation", "audio", "input", "platform", "bloodshot", "bloodsport.nav", "bnav"}:
    raise ValueError("unexpected SDK dependencies")
for name, package in packages.items():
    caps = {"audio": ["Fs"], "bloodsport.audio": ["Fs"], "physics": ["Scheduler"], "bbox3d": ["Scheduler"]}.get(name, [])
    if package["caps"] != caps or package["allow_ffi"] != (name == "platform_web"):
        raise ValueError(f"unexpected grants for {name}")
members = ["app", *("sdk/" + pkg["path"] for pkg in packages.values())]
(folder / "workspace.blood").write_text(
    'Workspace { toolchain: "0.0.25", members: ' + json.dumps(members) + ' }\n')
PY
"$project/build.sh"
tools/cli/bloodsport kit "$kit" --audit "$project/sdk" "${args[@]}" > "$project/audit.json"
python3 "$project/examples/relay/check_web.py"
if [[ ${2:-} == --pressure ]]; then
    python3 "$project/examples/relay/pressure.py"
fi
