#!/usr/bin/env bash
# Exercise existing application entry points without copying any checkout adapters.
set -euo pipefail
case ${1:-} in
    lockgate) roots=(bloodsport.audio bloodsport.nav nav_web physics audio_sdl) ;;
    pulse) roots=(headless platform_native platform_web) ;;
    *) echo 'Usage: scripts/conformance/hosts.sh pulse|lockgate' >&2; exit 2 ;;
esac
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
export BLOOD=${BLOOD:-$(command -v blood)}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
args=()
for name in "${roots[@]}"; do args+=(--package "$name"); done
python3 scripts/sdk.py "$stage/kit.tar.gz" --with-hosts
python3 scripts/sdk.py "$stage/kit.tar.gz" --install "$stage/sdk" "${args[@]}"
python3 scripts/sdk.py "$stage/kit.tar.gz" --audit "$stage/sdk" "${args[@]}" > "$stage/install.json"
if [[ $1 == lockgate ]]; then
    # Lockgate generates binaries next to its sources. Use a disposable copy.
    mkdir -p "$stage/project/examples"
    cp -R examples/lockgate "$stage/project/examples/"
    cp -R "$stage/sdk"/{packages,backends,vendor} "$stage/project/"
    (
        cd "$stage/project"
        timeout 720s sh examples/lockgate/build.sh
        timeout 180s python3 examples/lockgate/soak.py --cycles 2
    )
else
    cp -R examples/platform-runner/external/{cli,model,bridge,native,run.sh,pulse.cfg,public,check.py,timing.py} "$stage/"
    (
        cd "$stage"
        cp sdk/backends/platform-web/host.js public/
        python3 - <<'PY'
import json
from pathlib import Path
packages = json.loads(Path("install.json").read_text())["packages"]
members = ["cli", "model", "native", "bridge"] + ["sdk/"+p["path"] for p in packages.values()]
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25",members:'+json.dumps(members)+'}')
PY
        timeout 240s ./run.sh check
    )
fi
python3 scripts/sdk.py "$stage/kit.tar.gz" --audit "$stage/sdk" "${args[@]}" > "$stage/after.json"
cmp "$stage/install.json" "$stage/after.json"
