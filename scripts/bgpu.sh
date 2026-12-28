#!/usr/bin/env bash
# Get the pinned sources of bgpu, the native graphics library, under .tools.
# A Blood program compiles these packages into itself. See backends/gfx-native/build.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
version=v0.1.4
revision=b8861d39cbf95a7ef74e9306b3cf249878486115
prefix=$root/.tools/bgpu-$version
report() { printf 'export WGPU_HOME=%q\n' "$prefix"; }
if [[ -d $prefix/packages && $(cat "$prefix/bgpu-revision" 2>/dev/null) == "$revision" ]]; then
    report
    exit 0
fi
[[ ! -e $prefix ]] || { echo "Unexpected or older files in $prefix. Move them away and run this again." >&2; exit 1; }
mkdir -p "$root/.tools"
stage=$(mktemp -d "$root/.tools/bgpu.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
git init -q "$stage/source"
git -C "$stage/source" fetch -q --depth 1 https://github.com/Joseluk/bgpu "$revision"
git -C "$stage/source" -c advice.detachedHead=false checkout -q FETCH_HEAD
test "$(git -C "$stage/source" rev-parse HEAD)" = "$revision"
mkdir -p "$stage/host/packages"
cp -R "$stage/source/pkg/"{bgpu,bgpu-core,bgpu-d3d12,bgpu-gl,bgpu-hal,bgpu-metal,bgpu-types,bgpu-vk,bnaga} "$stage/host/packages/"
cp "$stage/source/"{LICENSE,THIRD-PARTY-NOTICES.md} "$stage/host/"
echo "$revision" > "$stage/host/bgpu-revision"
mv "$stage/host" "$prefix"
report
