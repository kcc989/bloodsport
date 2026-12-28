#!/usr/bin/env bash
# Materialize a standalone source tree. Never write into an existing directory.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
dest=${1:?Choose a new directory}
if [[ $# -gt 2 || ($# -eq 2 && $2 != --headless) ]]; then exit 2; fi
mkdir -- "$dest"
mkdir "$dest/sdk"
cp -R "$here"/{pulse.cfg,model,cli,run.sh,README.md} "$dest/"
cp -R "$root"/packages/{platform,input} "$root"/backends/headless "$dest/sdk/"
if [[ ${2:-} == --headless ]]; then
    cat >"$dest/workspace.blood" <<'WORKSPACE'
Workspace {
    toolchain:"0.0.25"
    members:["sdk/input","sdk/platform","sdk/headless","model","cli"]
}
WORKSPACE
    exit 0
fi
cp -R "$here"/{workspace.blood,native,bridge,public,check.py,timing.py} "$dest/"
cp -R "$root"/backends/platform-native "$dest/sdk/"
cp "$root"/backends/platform-web/host.js "$dest/public/"
