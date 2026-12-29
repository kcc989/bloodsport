#!/usr/bin/env bash
# Pack the current commit as a release: the tools, all packages and a complete kit, without Git history.
# The same commit and version always give the same archive.
set -euo pipefail
if [[ $# != 2 || ! $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.]+)?$ ]]; then
    echo "usage: scripts/release.sh VERSION FOLDER, for example 0.1.0 dist" >&2
    exit 2
fi
version=$1
mkdir -p "$2"
folder=$(cd "$2" && pwd)
cd "$(dirname "$0")/.."
name=bloodsport-sdk-$version
archive=$folder/$name.tar.gz
if [[ -e $archive ]]; then
    echo "$archive already exists" >&2
    exit 1
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT

tools/cli/bloodsport kit "$stage/kit.tar.gz" --with-hosts --with-extras
printf '%s\n' "$version" > "$stage/VERSION"
chmod 644 "$stage/kit.tar.gz" "$stage/VERSION"

# The Bloodshot sources are large, and only these parts have a use outside this repository.
git archive --format=tar --prefix="$name/" --add-file="$stage/kit.tar.gz" --add-file="$stage/VERSION" \
    -o "$stage/rest.tar" HEAD -- . ':(exclude).github' ':(exclude)vendor/bloodshot/src' ':(exclude)vendor/bloodshot.sha256' \
    ':(exclude,glob)**/evidence/**' ':(exclude,glob)**/*.png' ':(exclude,glob)tools/cli/test_*.py' \
    ':(exclude)scripts/release.sh' ':(exclude)scripts/check-release.sh'
git archive --format=tar --prefix="$name/" -o "$stage/bloodshot.tar" HEAD -- \
    vendor/bloodshot/src/linux/geometry.wgsl.inc vendor/bloodshot/src/sim/particles/{system,particles_tests}.blood \
    vendor/bloodshot/src/core/luma.blood vendor/bloodshot/src/mac/shaders/particle.metal.inc
mkdir "$stage/tree"
tar xf "$stage/rest.tar" -C "$stage/tree"
tar xf "$stage/bloodshot.tar" -C "$stage/tree"

python3 - "$stage/tree" "$archive" "$(git log -1 --format=%ct)" <<'PY'
import gzip
from pathlib import Path
import sys
import tarfile

tree, archive, time = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
with open(archive, "xb") as raw, gzip.GzipFile("", "wb", mtime=0, fileobj=raw) as packed, \
        tarfile.open(fileobj=packed, mode="w", format=tarfile.PAX_FORMAT) as out:
    for path in sorted(p for p in tree.rglob("*") if p.is_symlink() or p.is_file()):
        item = out.gettarinfo(path, path.relative_to(tree).as_posix())
        item.uid = item.gid = 0
        item.uname = item.gname = ""
        item.mtime = time
        item.mode = 0o755 if item.mode & 0o100 else 0o644
        if item.isreg():
            with open(path, "rb") as source:
                out.addfile(item, source)
        else:
            out.addfile(item)
PY
cd "$folder"
shasum -a 256 "$name.tar.gz" > "$name.tar.gz.sha256"
cat "$name.tar.gz.sha256"
