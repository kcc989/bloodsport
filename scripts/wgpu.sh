#!/usr/bin/env bash
# Install the pinned Linux offscreen test host under .tools.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -sm) == "Linux x86_64" ]] || { echo 'Expected Linux x86-64' >&2; exit 1; }
version=v29.0.1.1
digest=95a4d90c071005a98d03eab348beaa6b07e16eb00d1dcdb9f8348f75eb97ec5a
asset=wgpu-linux-x86_64-release.zip
mkdir -p .tools
stage=$(mktemp -d .tools/wgpu.XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
archive=${1:-$stage/$asset}
if [[ $# -eq 0 ]]; then
    curl --retry 1 --connect-timeout 15 --max-time 120 -fsSL \
        "https://github.com/gfx-rs/wgpu-native/releases/download/$version/$asset" -o "$archive"
fi
echo "$digest  $archive" | sha256sum -c -
unzip -q "$archive" -d "$stage/host"
test "$(cat "$stage/host/wgpu-native-meta/wgpu-native-git-tag")" = "$version"
test -f "$stage/host/include/webgpu/webgpu.h"
test -f "$stage/host/lib/libwgpu_native.so"
prefix=".tools/wgpu-$version"
if [[ -e "$prefix" ]]; then
    diff -qr "$stage/host" "$prefix"
else
    mv -T "$stage/host" "$prefix"
fi
printf 'export WGPU_HOME=%q\n' "$PWD/$prefix"
