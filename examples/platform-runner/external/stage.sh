#!/usr/bin/env bash
# Materialize a standalone source tree. Never write into an existing directory.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
dest=${1:?Choose a new directory}
mkdir -- "$dest"
mkdir "$dest/sdk"
cp -R "$here"/{workspace.blood,pulse.cfg,native,model,public,run.sh,check.py,README.md} "$dest/"
cp -R "$root"/packages/{platform,input} "$root"/backends/platform-native "$dest/sdk/"
cp "$root"/backends/platform-web/host.js "$dest/public/"
