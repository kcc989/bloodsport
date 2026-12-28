#!/usr/bin/env bash
# Build the existing animation and articulated physics consumers outside the checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$PWD/.tools/blood:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
kit=$stage/hosts.tar.gz
python3 scripts/sdk.py "$kit" --with-hosts
select_sources() {
    local project=$1
    shift
    mkdir -p "$stage/$project/examples"
    python3 scripts/sdk.py "$kit" --install "$stage/$project/sdk" "$@" >"$stage/$project/members.json"
    python3 scripts/sdk.py "$kit" --audit "$stage/$project/sdk" "$@" >"$stage/$project/lock.json"
}
select_sources motion --package physical_pose --package character
select_sources pose --package animation --package assets --package gfx --gfx-adapter lit
mkdir -p "$stage/motion/examples/physics"
cp -R examples/physics/character "$stage/motion/examples/physics/"
mkdir "$stage/pose/examples/animation"
cp examples/animation/*.blood "$stage/pose/examples/animation/"
(
    cd "$stage/pose"
    python3 - <<'PY'
import json
from pathlib import Path
lock = json.loads(Path("lock.json").read_text())
assert set(lock["packages"]) == {"assets", "animation", "gfx", "bloodshot"}
members = ["examples/animation"] + ["sdk/" + package["path"] for package in lock["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25", members:' + json.dumps(members) + '}')
PY
    blood check
    blood test
    blood run demo.main
)
(
    cd "$stage/motion"
    # The sample builds Rapier under its own backend directory. Keep generated
    # artifacts outside the audited installation in a disposable build copy.
    cp -R sdk/{backends,packages} .
    test ! -e packages/gfx
    test ! -e packages/assets
    test ! -e packages/physics/sensing
    timeout 600s examples/physics/character/verify.sh --web
)
for project in motion pose; do
    (cd "$stage/$project/sdk" && sha256sum --quiet -c SHA256SUMS)
done
