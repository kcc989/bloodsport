#!/usr/bin/env bash
# Materialize a standalone source tree. Never write into an existing directory.
set -euo pipefail
unset PYTHONOPTIMIZE CDPATH
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
if ! [[ $# == 1 || ( $# == 2 && $2 == --headless ) || ( $# == 3 && $2 == --kit && -f $3 ) ]]; then
    echo "Usage: $0 NEW_DIRECTORY [--headless | --kit HOST_ARCHIVE]" >&2
    exit 2
fi
dest=$1
if [[ $dest != /* ]]; then dest=$PWD/$dest; fi
mkdir -- "$dest"
if [[ ${2:-} == --kit ]]; then
    # Preserve the kit layout, lock and notices. Only the JS adapter is
    # copied into the served directory. The full installation stays private.
    selection=(--package headless --package platform_native --package platform_web)
    if ! "$root/tools/cli/bloodsport" kit "$3" --install "$dest/sdk" "${selection[@]}"; then
        # Only remove our own empty directory. Leave partial output for inspection.
        rmdir -- "$dest" 2>/dev/null || true
        echo "Cannot install Pulse. Check the host archive and destination." >&2
        exit 1
    fi
    "$root/tools/cli/bloodsport" kit "$3" --audit "$dest/sdk" "${selection[@]}"
    cat >"$dest/workspace.blood" <<'WORKSPACE'
Workspace {
    toolchain:"0.0.25"
    members:["sdk/packages/input","sdk/packages/platform","sdk/backends/headless",
             "sdk/backends/platform-native","model","cli","native","bridge"]
}
WORKSPACE
    web=$dest/sdk/backends/platform-web/host.js
else
    mkdir "$dest/sdk"
    cp -R "$root"/packages/{platform,input} "$root"/backends/headless "$dest/sdk/"
    web=$root/backends/platform-web/host.js
fi
cp -R "$here"/{pulse.cfg,model,cli,run.sh,README.md} "$dest/"
if [[ ${2:-} == --headless ]]; then
    cat >"$dest/workspace.blood" <<'WORKSPACE'
Workspace {
    toolchain:"0.0.25"
    members:["sdk/input","sdk/platform","sdk/headless","model","cli"]
}
WORKSPACE
    exit 0
fi
if [[ $# == 1 ]]; then
    cp "$here/workspace.blood" "$dest/"
    cp -R "$root"/backends/platform-native "$dest/sdk/"
fi
cp -R "$here"/{native,bridge,public,check.py,timing.py} "$dest/"
cp "$web" "$dest/public/"
