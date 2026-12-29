#!/usr/bin/env bash
# Build one movable, offline model importer in a fresh application directory.
set -euo pipefail
if (($# < 1 || $# > 2)); then
    echo "Usage: $0 NEW_DIRECTORY [HOST_KIT.tar.gz]" >&2
    exit 2
fi
dest=$(realpath -m "$1")
archive=
if (($# == 2)); then archive=$(realpath -e "$2"); fi
cd "$(dirname "$0")/../../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
if [[ ! -x "$blood" ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
if [[ ! $archive ]]; then
    archive=$stage/sdk.tar.gz
    tools/cli/bloodsport kit "$archive" --with-hosts
fi
mkdir "$dest"
packages=(--package assets --package animation)
tools/cli/bloodsport kit "$archive" --install "$dest/sdk" "${packages[@]}" > "$dest/members.json"
tools/cli/bloodsport kit "$archive" --audit "$dest/sdk" "${packages[@]}" >/dev/null
if [[ ! -f $dest/sdk/packages/assets/cook_texture.py ]]; then
    echo "Rebuild the source kit using --with-hosts for offline texture decoding" >&2
    exit 1
fi
cp -R examples/assets/import/{native,reader,model.py} "$dest/"
cd "$dest"
python3 - <<'PY'
import json
from pathlib import Path

members = json.loads(Path("members.json").read_text())
Path("workspace.blood").write_text('Workspace {toolchain:"0.0.25",members:'+
                                   json.dumps(members+["native","reader"])+'}')
PY
"$blood" check
"$blood" build importer.main -o cook
python3 model.py --help
